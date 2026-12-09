using System.Text.Json;
using TD.BotAccounts;

try
{
    var input = JsonSerializer.Deserialize<Dictionary<string, string>>(Console.In.ReadToEnd())
        ?? throw new ArgumentException("Missing request.");
    var local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
    var overrideRoot = Environment.GetEnvironmentVariable("DASHBOARD_TEST_ROOT");
    var td = overrideRoot ?? Path.Combine(local, "TD");
    var catalogRoot = Path.Combine(td, "BotAccounts");
    var knownRoots = overrideRoot is null
        ? new[] { Path.Combine(local, "CadBot", "2026", "data", "profiles"),
                  Path.Combine(local, "RevitBot", "2025", "data", "profiles") }
        : new[] { Path.Combine(td, "test-profiles") };
    var catalog = new SharedAccountCatalog(catalogRoot, Path.Combine(td, "BotAccountHomes"), knownRoots);
    var action = input.GetValueOrDefault("action") ?? "";
    var id = input.GetValueOrDefault("id") ?? "";
    var name = input.GetValueOrDefault("name")?.Trim() ?? "";
    object result;
    switch (action)
    {
        case "resolveHome":
            result = new { home = catalog.GetCodexHome(id) };
            break;
        case "add":
            if (string.IsNullOrWhiteSpace(name) || name.Length > 120 || name.Any(char.IsControl))
                throw new ArgumentException("Tên phải có 1–120 ký tự trên một dòng.");
            var profile = new SharedAccountMetadata(Guid.NewGuid().ToString("N"), name, Platform: "codex");
            catalog.Create(profile, null);
            result = new { id = profile.Id };
            break;
        case "rename":
            if (string.IsNullOrWhiteSpace(name) || name.Length > 120 || name.Any(char.IsControl))
                throw new ArgumentException("Tên phải có 1–120 ký tự trên một dòng.");
            catalog.Update(id, old => old.Platform == "codex" ? old with { DisplayName = name } :
                throw new ArgumentException("Profile không thuộc Codex."));
            result = new { id };
            break;
        case "remove":
            if (catalog.Get(id).Platform != "codex") throw new ArgumentException("Profile không thuộc Codex.");
            catalog.Remove(id);
            result = new { id };
            break;
        default:
            throw new ArgumentException("Thao tác không hợp lệ.");
    }
    Console.WriteLine(JsonSerializer.Serialize(new { ok = true, result }));
}
catch (Exception error)
{
    Console.WriteLine(JsonSerializer.Serialize(new { ok = false, error = error.Message }));
    Environment.ExitCode = 1;
}
