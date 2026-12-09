using System.Diagnostics;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace TD.BotAccounts;

// Source-linked by both clients. This catalog contains labels and opaque home paths only.
// Authentication files, the OS keyring, native conversations and application settings are
// deliberately outside this component's read/write surface.
internal sealed record SharedAccountMetadata(string Id, string DisplayName, string? Email = null,
    string? PlanType = null, DateTimeOffset? LastUsedUtc = null, string Platform = "codex");

internal sealed class SharedAccountCatalog
{
    private sealed record Entry(SharedAccountMetadata Profile, string? CodexHome, string? SignOutRevision = null);
    private sealed class Catalog
    {
        [JsonRequired] public int Schema { get; set; } = 1;
        [JsonRequired] public List<Entry> Accounts { get; set; } = [];
        [JsonRequired] public List<string> RemovedIds { get; set; } = [];
    }

    private static readonly JsonSerializerOptions Json = new()
        { PropertyNamingPolicy = JsonNamingPolicy.CamelCase, PropertyNameCaseInsensitive = true, WriteIndented = true };
    private readonly string _catalogRoot, _homesRoot;
    private readonly string[] _knownRoots;
    private string CatalogFile => Path.Combine(_catalogRoot, "catalog.json");
    internal string Revision
    {
        get
        {
            RejectReparsePath(CatalogFile);
            var file = new FileInfo(CatalogFile);
            return file.Exists ? $"{file.LastWriteTimeUtc.Ticks}:{file.Length}" : "missing";
        }
    }

    internal SharedAccountCatalog(string catalogRoot, string homesRoot, IEnumerable<string> knownRoots)
    {
        _catalogRoot = NormalizeRoot(catalogRoot);
        _homesRoot = NormalizeRoot(homesRoot);
        _knownRoots = knownRoots.Select(NormalizeRoot).Distinct(StringComparer.OrdinalIgnoreCase)
            .OrderBy(path => path, StringComparer.OrdinalIgnoreCase).ToArray();
        if (_knownRoots.Length == 0) throw new ArgumentException("Known account roots are required.");
        EnsureDirectory(_catalogRoot);
        RejectReparsePath(_homesRoot);
        foreach (var root in _knownRoots) RejectReparsePath(root);
    }

    internal IReadOnlyList<SharedAccountMetadata> List() => Transaction(catalog =>
        catalog.Accounts.Select(entry => entry.Profile).OrderByDescending(profile => profile.LastUsedUtc)
            .ThenBy(profile => profile.DisplayName).ToArray());

    internal SharedAccountMetadata Get(string id) => Transaction(catalog => Find(catalog, id).Profile);

    internal IReadOnlyDictionary<string, string> ListSignOutRevisions() => Transaction(catalog =>
        (IReadOnlyDictionary<string, string>)catalog.Accounts.Where(entry => entry.SignOutRevision is not null)
            .ToDictionary(entry => entry.Profile.Id, entry => entry.SignOutRevision!, StringComparer.Ordinal));

    internal void NotifySignedOut(string id) => Transaction(catalog =>
    {
        var entry = Find(catalog, id);
        // Only Codex authentication is shared. A private provider sign-out cannot
        // invalidate the other application's independent provider session.
        if (entry.Profile.Platform != "codex") return false;
        catalog.Accounts[catalog.Accounts.IndexOf(entry)] = entry with { SignOutRevision = Guid.NewGuid().ToString("N") };
        return true;
    });

    internal SharedAccountMetadata Create(SharedAccountMetadata profile, int? maximumProfiles) => Transaction(catalog =>
    {
        ValidateProfile(profile);
        if (catalog.Accounts.Any(entry => entry.Profile.Id == profile.Id) || catalog.RemovedIds.Contains(profile.Id))
            throw new InvalidDataException("The shared account identity already exists.");
        if (maximumProfiles is { } maximum && catalog.Accounts.Count(entry => entry.Profile.Platform == profile.Platform) >= maximum)
            throw new InvalidOperationException("This platform has reached its saved account limit.");
        // Only Codex has a verified shared, process-configured CLI home. Other providers
        // share labels while retaining their application-specific native configuration.
        var home = profile.Platform == "codex" ? Path.Combine(_homesRoot, profile.Id, "codex") : null;
        if (home is not null) { ValidateHome(profile, home); EnsureDirectory(home); }
        catalog.Accounts.Add(new(profile, home));
        return profile;
    });

    internal SharedAccountMetadata Update(string id, Func<SharedAccountMetadata, SharedAccountMetadata> change) => Transaction(catalog =>
    {
        var previous = Find(catalog, id);
        var next = change(previous.Profile);
        ValidateProfile(next);
        if (next.Id != previous.Profile.Id || next.Platform != previous.Profile.Platform)
            throw new InvalidDataException("An account update cannot change its identity or platform.");
        catalog.Accounts[catalog.Accounts.IndexOf(previous)] = previous with { Profile = next };
        return next;
    });

    internal string GetCodexHome(string id) => Transaction(catalog =>
    {
        var entry = Find(catalog, id);
        if (entry.Profile.Platform != "codex" || entry.CodexHome is null)
            throw new InvalidDataException("This provider does not have a shared Codex home.");
        ValidateHome(entry.Profile, entry.CodexHome);
        EnsureDirectory(entry.CodexHome);
        return entry.CodexHome;
    });

    internal void Remove(string id) => Transaction(catalog =>
    {
        var entry = Find(catalog, id);
        catalog.Accounts.Remove(entry);
        catalog.RemovedIds.Add(id); // Prevent an unchanged legacy label from being reimported.
        return true;
    });

    private T Transaction<T>(Func<Catalog, T> action)
    {
        EnsureDirectory(_catalogRoot);
        var lockPath = Path.Combine(_catalogRoot, "catalog.lock");
        var timer = Stopwatch.StartNew();
        FileStream? lease = null;
        while (lease is null)
        {
            RejectReparsePath(lockPath);
            try { lease = new FileStream(lockPath, FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None); }
            catch (IOException) when (timer.Elapsed < TimeSpan.FromSeconds(10)) { Thread.Sleep(20); }
        }
        using (lease)
        {
            RejectReparsePath(lockPath);
            var catalog = Read<Catalog>(CatalogFile);
            if (catalog is null)
            {
                if (File.Exists(CatalogFile)) throw new InvalidDataException("The shared account catalog cannot be null.");
                catalog = new();
            }
            ValidateCatalog(catalog);
            var before = JsonSerializer.Serialize(catalog, Json);
            ImportLegacyLabels(catalog);
            var result = action(catalog);
            var after = JsonSerializer.Serialize(catalog, Json);
            if (before != after) WriteAtomic(CatalogFile, after);
            return result;
        }
    }

    private void ImportLegacyLabels(Catalog catalog)
    {
        foreach (var root in _knownRoots)
        {
            RejectReparsePath(root);
            if (!Directory.Exists(root)) continue;
            foreach (var directory in Directory.EnumerateDirectories(root).OrderBy(path => path, StringComparer.OrdinalIgnoreCase))
            {
                var id = Path.GetFileName(directory);
                if (!IsId(id) || catalog.RemovedIds.Contains(id)) continue;
                RejectReparsePath(directory);
                var path = Path.Combine(directory, "profile.json");
                var profile = Read<SharedAccountMetadata>(path);
                if (profile is null) continue;
                // Legacy records without a platform were Codex records.
                profile = profile with { Platform = NormalizePlatform(profile.Platform) };
                ValidateProfile(profile);
                if (profile.Id != id) throw new InvalidDataException("A legacy account identity does not match its directory.");
                var existing = catalog.Accounts.FirstOrDefault(entry => entry.Profile.Id == id);
                if (existing is not null)
                {
                    if (existing.Profile.Platform != profile.Platform)
                        throw new InvalidDataException("The same account identity has conflicting platforms.");
                    continue; // The catalog is authoritative; importing must never undo a rename.
                }
                var home = profile.Platform == "codex" ? Path.Combine(directory, "codex") : null;
                if (home is not null) ValidateHome(profile, home);
                catalog.Accounts.Add(new(profile, home));
            }
        }
    }

    private void ValidateCatalog(Catalog catalog)
    {
        if (catalog.Schema != 1 || catalog.Accounts is null || catalog.RemovedIds is null
            || catalog.Accounts.Count > 10000 || catalog.RemovedIds.Count > 10000)
            throw new InvalidDataException("Unsupported shared account catalog.");
        var seen = new HashSet<string>(StringComparer.Ordinal);
        foreach (var id in catalog.RemovedIds)
            if (!IsId(id) || !seen.Add(id)) throw new InvalidDataException("Invalid removed account identity.");
        foreach (var entry in catalog.Accounts)
        {
            if (entry?.Profile is null) throw new InvalidDataException("Invalid shared account metadata.");
            ValidateProfile(entry.Profile);
            if (!seen.Add(entry.Profile.Id)) throw new InvalidDataException("Duplicate shared account identity.");
            if (entry.SignOutRevision is not null && (entry.Profile.Platform != "codex" || !IsId(entry.SignOutRevision)))
                throw new InvalidDataException("Invalid shared Codex sign-out revision.");
            if (entry.Profile.Platform == "codex")
            {
                if (entry.CodexHome is null) throw new InvalidDataException("A shared Codex home is required.");
                ValidateHome(entry.Profile, entry.CodexHome);
            }
            else if (entry.CodexHome is not null) throw new InvalidDataException("A provider cannot use another provider's home.");
        }
    }

    private void ValidateHome(SharedAccountMetadata profile, string home)
    {
        if (!Path.IsPathFullyQualified(home)) throw new InvalidDataException("A shared account home must be absolute.");
        var absolute = Path.GetFullPath(home);
        if (!_knownRoots.Append(_homesRoot).Any(root => string.Equals(absolute,
                Path.Combine(root, profile.Id, "codex"), StringComparison.OrdinalIgnoreCase)))
            throw new InvalidDataException("A shared account home is outside its allowed account roots.");
        RejectReparsePath(absolute);
    }

    private static Entry Find(Catalog catalog, string id)
    {
        if (!IsId(id)) throw new ArgumentException("Invalid account profile ID.");
        return catalog.Accounts.FirstOrDefault(entry => entry.Profile.Id == id)
            ?? throw new InvalidDataException("The account profile does not exist.");
    }

    private static void ValidateProfile(SharedAccountMetadata profile)
    {
        if (!IsId(profile.Id) || string.IsNullOrWhiteSpace(profile.DisplayName) || profile.DisplayName.Length > 120
            || profile.DisplayName.Any(char.IsControl) || !ValidOptional(profile.Email, 320)
            || !ValidOptional(profile.PlanType, 120) || NormalizePlatform(profile.Platform) != profile.Platform)
            throw new InvalidDataException("Invalid nonsecret account metadata.");
    }

    private static bool ValidOptional(string? value, int maximum) => value is null || (value.Length <= maximum && !value.Any(char.IsControl));
    private static bool IsId(string? id) => Guid.TryParseExact(id, "N", out var parsed)
        && string.Equals(id, parsed.ToString("N"), StringComparison.Ordinal);
    private static string NormalizePlatform(string? platform)
    {
        var id = string.IsNullOrWhiteSpace(platform) ? "codex" : platform.Trim().ToLowerInvariant();
        if (id is not ("codex" or "claude" or "gemini" or "cursor"))
            throw new InvalidDataException("Unsupported account platform.");
        return id;
    }

    private static T? Read<T>(string path)
    {
        RejectReparsePath(path);
        if (!File.Exists(path)) return default;
        if (new FileInfo(path).Length > 4 * 1024 * 1024) throw new InvalidDataException("Account metadata is too large.");
        try { return JsonSerializer.Deserialize<T>(File.ReadAllText(path), Json); }
        catch (JsonException error) { throw new InvalidDataException("Account metadata is invalid.", error); }
    }

    private static void WriteAtomic(string path, string json)
    {
        RejectReparsePath(path);
        var temporary = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try
        {
            using (var output = new FileStream(temporary, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            using (var writer = new StreamWriter(output, new System.Text.UTF8Encoding(false), leaveOpen: true))
            { writer.Write(json); writer.Flush(); output.Flush(flushToDisk: true); }
            RejectReparsePath(path);
            File.Move(temporary, path, overwrite: true);
        }
        finally { if (File.Exists(temporary)) File.Delete(temporary); }
    }

    private static string NormalizeRoot(string path)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(path);
        return Path.TrimEndingDirectorySeparator(Path.GetFullPath(path));
    }

    internal static void EnsureDirectory(string path)
    {
        RejectReparsePath(path);
        Directory.CreateDirectory(path);
        RejectReparsePath(path);
    }

    internal static void RejectReparsePath(string path)
    {
        var current = Path.GetFullPath(path);
        while (true)
        {
            try
            {
                if ((File.GetAttributes(current) & FileAttributes.ReparsePoint) != 0)
                    throw new InvalidDataException("Account state cannot use a symbolic link or junction.");
            }
            catch (FileNotFoundException) { }
            catch (DirectoryNotFoundException) { }
            var parent = Path.GetDirectoryName(current);
            if (parent is null || parent == current) break;
            current = parent;
        }
    }
}
