import json
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, simpledialog, ttk

ROOT = Path(os.environ["LOCALAPPDATA"]) / "TD" / "BotAccounts"
CATALOG = ROOT / "catalog.json"
def codex_executable():
    settings = Path(__file__).with_name("executables.local.json")
    path = Path(json.loads(settings.read_text(encoding="utf-8-sig"))["codex"])
    if not path.is_absolute() or path.drive.startswith(chr(92)) or path.name.lower() != "codex.exe" or not path.is_file():
        raise RuntimeError("Configure the absolute local path to codex.exe.")
    return str(path)

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
REFRESH_INTERVAL_MS = 5 * 60 * 1000
BRIDGE = Path(__file__).resolve().parent / "AccountBridge" / "bin" / "Release" / "net8.0" / "AccountBridge.exe"

class Dashboard:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Codex · Tài khoản")
        self.root.geometry("1000x800")
        self.configure_fonts()
        self.root.protocol("WM_DELETE_WINDOW", self.minimize)
        self.queue = queue.Queue()
        self.accounts = []
        self.usage = {}
        self.pending = set()
        self.watch_uid = self.watch_ready = self.watch_thread = self.watch_stop = None
        self.next_watch = self.event_count = 0
        self.last_attempt = {}
        self.last_success = {}
        self.availability = {}
        self.account_emails = {}
        self.desktop_email = None
        self.active_id = None
        self.desktop_item = {"profile": {"id": "desktop"}, "codexHome": str(Path.home() / ".codex"), "desktop": True}
        self.selected = None
        self.mini = None
        self.catalog_stamp = None
        self.sort_column = "five"
        self.sort_descending = True
        self.column_titles = {"name": "Tài khoản", "five": "5 giờ còn lại",
                              "weekly": "Tuần còn lại", "state": "Trạng thái"}

        frame = ttk.Frame(self.root, padding=18)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Tài khoản Codex", font=("Segoe UI", 18, "bold")).pack(anchor="w")
        ttk.Label(frame, text="Profile dùng chung với Revit Bot · Usage được đọc theo từng tài khoản").pack(anchor="w", pady=(2, 12))
        self.table = ttk.Treeview(frame, columns=("name", "five", "weekly", "state"), show="headings", height=10)
        for col, name, width in [("name", "Tài khoản", 210), ("five", "5 giờ còn lại", 125), ("weekly", "Tuần còn lại", 125), ("state", "Trạng thái", 220)]:
            self.table.heading(col, text=name, command=lambda column=col: self.sort_by(column))
            self.table.column(col, width=width, anchor="w")
        sort_bar = ttk.Frame(frame)
        sort_bar.pack(fill="x", pady=(0, 4))
        ttk.Label(sort_bar, text="Sắp xếp", foreground="#64748b").pack(side="left", padx=(0, 8))
        for column, title in (("name", "Tài khoản"), ("five", "5 giờ"), ("weekly", "Tuần"), ("state", "Trạng thái")):
            ttk.Button(sort_bar, text=title, command=lambda c=column: self.sort_by(c)).pack(side="left", padx=(0, 4))
        account_area = ttk.Frame(frame)
        account_area.pack(fill="x")
        self.account_canvas = tk.Canvas(account_area, height=270, bg="#f5f7fb", highlightthickness=0)
        scrollbar = ttk.Scrollbar(account_area, orient="vertical", command=self.account_canvas.yview)
        self.account_canvas.configure(yscrollcommand=scrollbar.set)
        self.account_canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.account_canvas.bind("<Button-1>", self.select_card)
        self.account_canvas.bind("<MouseWheel>", lambda event: self.account_canvas.yview_scroll(int(-event.delta / 120), "units"))
        self.account_canvas.bind("<Configure>", lambda event: self.draw_cards())
        self.bold_font = tkfont.Font(self.root, font=tkfont.nametofont("TkDefaultFont"))
        self.bold_font.configure(weight="bold")
        self.table.tag_configure("active", font=self.bold_font)
        self.table.bind("<<TreeviewSelect>>", self.on_select)
        account_actions = ttk.Frame(frame)
        account_actions.pack(fill="x", pady=(8, 0))
        ttk.Button(account_actions, text="Add", command=self.add_account).pack(side="left")
        ttk.Button(account_actions, text="Rename", command=self.rename_account).pack(side="left", padx=6)
        ttk.Button(account_actions, text="Remove", command=self.remove_account).pack(side="left")
        bar = ttk.Frame(frame)
        bar.pack(fill="x", pady=(12, 0))
        ttk.Button(bar, text="Đọc usage", command=self.refresh_selected).pack(side="left")
        ttk.Button(bar, text="Đọc tất cả", command=self.refresh_all).pack(side="left", padx=6)
        ttk.Button(bar, text="Chọn còn nhiều", command=self.choose_available).pack(side="left", padx=6)
        ttk.Button(bar, text="Đăng nhập profile", command=self.login).pack(side="left", padx=6)
        ttk.Button(bar, text="Thu gọn", command=self.minimize).pack(side="right")
        self.status = ttk.Label(frame, text="Chọn tài khoản để xem hoặc mở Codex.")
        self.status.pack(anchor="w", pady=(8, 0))
        self.load()
        self.root.after(200, self.poll)
        self.root.after(3000, self.check_catalog)
        self.root.after(100, self.automatic_refresh)

    def configure_fonts(self):
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
            tkfont.nametofont(name).configure(family="Segoe UI", size=10)
        regular = tkfont.nametofont("TkDefaultFont")
        heading = tkfont.nametofont("TkHeadingFont")
        heading.configure(weight="bold")
        style = ttk.Style(self.root)
        style.configure("Treeview", font=regular, rowheight=regular.metrics("linespace") + 10)
        style.configure("Treeview.Heading", font=heading, padding=(4, 6))

    def automatic_refresh(self):
        now = time.monotonic()
        for item in [self.desktop_item, *self.accounts]:
            uid = item["profile"]["id"]
            interval = 60 if uid == self.selected else REFRESH_INTERVAL_MS / 1000
            if now - self.last_attempt.get(uid, float("-inf")) >= interval:
                self.start_read(item)
        self.root.after(1000, self.automatic_refresh)

    def load(self):
        try:
            doc = json.loads(CATALOG.read_text(encoding="utf-8"))
            self.catalog_stamp = CATALOG.stat().st_mtime_ns
            self.accounts = [x for x in doc.get("accounts", [])
                             if x.get("profile", {}).get("platform", "codex") == "codex" and x.get("codexHome")]
        except (OSError, ValueError, TypeError) as exc:
            self.status.config(text="Không đọc được catalog Revit Bot: " + str(exc))
            self.accounts = []
        if self.selected and not any(item["profile"]["id"] == self.selected for item in self.accounts):
            self.selected = None
        self.update_active_account()
        self.redraw()

    def update_active_account(self):
        matches = []
        if self.desktop_email:
            for item in self.accounts:
                uid = item["profile"]["id"]
                email = self.account_emails.get(uid) or item["profile"].get("email")
                if isinstance(email, str) and email.casefold() == self.desktop_email.casefold():
                    matches.append(uid)
        self.active_id = matches[0] if len(matches) == 1 else None

    def check_catalog(self):
        try:
            if CATALOG.stat().st_mtime_ns != self.catalog_stamp:
                previous = {item["profile"]["id"] for item in self.accounts}
                self.load()
                for item in self.accounts:
                    if item["profile"]["id"] not in previous:
                        self.start_read(item)
                self.status.config(text="Đã cập nhật danh sách user từ Revit Bot.")
        except OSError:
            pass
        self.root.after(3000, self.check_catalog)

    def call_bridge(self, action, uid="", name=""):
        env = os.environ.copy()
        env.pop("DASHBOARD_TEST_ROOT", None)
        result = subprocess.run([str(BRIDGE)], input=json.dumps(
            {"action": action, "id": uid, "name": name}, ensure_ascii=False),
            capture_output=True, text=True, encoding="utf-8", timeout=15,
            env=env, creationflags=CREATE_NO_WINDOW)
        payload = json.loads(result.stdout)
        if result.returncode or not payload.get("ok"):
            raise RuntimeError(payload.get("error", "Account catalog rejected the request."))
        return payload["result"]

    def account_command(self, action, uid="", name=""):
        try:
            result = self.call_bridge(action, uid, name)
            self.load()
            return result
        except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
            messagebox.showerror("Tài khoản", str(error))
            return None

    def add_account(self):
        name = simpledialog.askstring("Add user", "Tên user Codex:", parent=self.root)
        if name is None:
            return
        result = self.account_command("add", name=name)
        if result:
            self.selected = result["id"]
            self.redraw()
            item = self.chosen()
            if item:
                self.start_read(item)
            self.status.config(text="Đã thêm profile. Chọn Đăng nhập profile để sử dụng.")

    def rename_account(self):
        item = self.chosen()
        if not item or item.get("desktop"):
            self.status.config(text="Chọn profile Revit Bot để đổi tên.")
            return
        uid = item["profile"]["id"]
        name = simpledialog.askstring("Rename user", "Tên mới:", initialvalue=item["profile"]["displayName"], parent=self.root)
        if name is None:
            return
        if self.account_command("rename", uid, name):
            self.selected = uid
            self.redraw()
            self.status.config(text="Đã đổi tên trong catalog dùng chung.")

    def remove_account(self):
        item = self.chosen()
        if not item or item.get("desktop"):
            self.status.config(text="Chọn profile Revit Bot để gỡ.")
            return
        uid = item["profile"]["id"]
        if not messagebox.askyesno("Remove user", f"Gỡ “{item['profile']['displayName']}” khỏi danh sách dùng chung của dashboard và Revit Bot?", parent=self.root):
            return
        if self.account_command("remove", uid):
            self.usage.pop(uid, None)
            self.availability.pop(uid, None)
            self.selected = None
            self.redraw()
            self.status.config(text="Đã gỡ profile khỏi danh sách dùng chung.")

    def sort_by(self, column):
        if self.sort_column == column:
            self.sort_descending = not self.sort_descending
        else:
            self.sort_column = column
            self.sort_descending = column in {"five", "weekly"}
        self.redraw()

    def sorted_accounts(self):
        def value(item):
            uid = item["profile"]["id"]
            row = self.usage.get(uid, ("—", "—", "Chưa đọc"))
            if self.sort_column == "name":
                return item["profile"].get("displayName", uid).casefold()
            if self.sort_column == "state":
                return row[2].casefold()
            text = row[0 if self.sort_column == "five" else 1]
            try:
                return float(text.split("%", 1)[0]) if "%" in text else None
            except (ValueError, TypeError):
                return None

        known = []
        unknown = []
        for item in self.accounts:
            key = value(item)
            if key is None:
                unknown.append(item)
            else:
                known.append((key, item))
        known.sort(key=lambda entry: entry[1]["profile"].get("displayName", "").casefold())
        known.sort(key=lambda entry: entry[0], reverse=self.sort_descending)
        unknown.sort(key=lambda item: item["profile"].get("displayName", "").casefold())
        sorted_items = [item for _, item in known] + unknown
        pinned_ids = [uid for uid in (self.active_id,) if uid is not None]
        pinned = [item for uid in dict.fromkeys(pinned_ids) for item in sorted_items if item["profile"]["id"] == uid]
        return pinned + [item for item in sorted_items if item not in pinned]

    def redraw(self):
        selected = self.selected
        self.table.delete(*self.table.get_children())
        for column, title in self.column_titles.items():
            direction = " ▼" if self.sort_descending else " ▲"
            self.table.heading(column, text=title + (direction if column == self.sort_column else ""))
        for item in self.sorted_accounts():
            profile = item["profile"]
            uid = profile["id"]
            row = self.usage.get(uid, ("—", "—", "Chưa đọc"))
            name = profile.get("displayName", uid)
            if uid == self.active_id:
                name += " · Desktop"
            self.table.insert("", "end", iid=uid, values=(name, *row),
                              tags=("active",) if uid == self.active_id else ())
        if selected and self.table.exists(selected):
            self.table.selection_set(selected)
        self.draw_cards()
        self.update_mini()

    @staticmethod
    def usage_parts(value):
        if "%" not in value:
            return None, "—", "Chưa có dữ liệu"
        percent, _, reset = value.partition(" · ")
        try:
            number = max(0, min(100, float(percent.rstrip("%"))))
        except ValueError:
            return None, "—", "Chưa có dữ liệu"
        return number, percent, ("Reset " + reset if reset else "Chưa có giờ reset")

    @staticmethod
    def draw_ring(canvas, x, y, size, five, weekly, background):
        width = max(5, int(size * .085))
        inset = width + 2
        for offset, value, color in ((0, five, "#2563eb"), (inset, weekly, "#16a085")):
            box = (x + offset, y + offset, x + size - offset, y + size - offset)
            canvas.create_oval(*box, outline="#dfe7ef", width=width)
            if value is not None and value > 0:
                extent = -359.9 if value >= 100 else -3.6 * value
                canvas.create_arc(*box, start=90, extent=extent, style="arc", outline=color, width=width)

    def draw_cards(self):
        if not hasattr(self, "account_canvas"):
            return
        canvas = self.account_canvas
        position = canvas.yview()[0]
        canvas.delete("all")
        width = max(canvas.winfo_width(), 850)
        items = self.sorted_accounts()
        for index, item in enumerate(items):
            profile = item["profile"]
            uid = profile["id"]
            row = self.usage.get(uid, ("—", "—", "Chưa đọc"))
            top = index * 90 + 4
            background = "#eaf2ff" if uid == self.selected else "#ffffff"
            canvas.create_rectangle(3, top, width - 5, top + 82, fill=background,
                                    outline="#a9c6fb" if uid == self.selected else "#e2e8f0")
            name = profile.get("displayName", uid)
            if uid == self.active_id:
                name += " · Desktop"
            active = uid == self.active_id
            canvas.create_text(18, top + 22, text=name, anchor="w", width=205, fill="#13213a",
                               font=("Segoe UI", 10, "bold" if active else "normal"))
            canvas.create_text(18, top + 57, text=row[2], anchor="w", width=205, fill="#64748b",
                               font=("Segoe UI", 8))
            five, five_text, five_reset = self.usage_parts(row[0])
            weekly, week_text, week_reset = self.usage_parts(row[1])
            self.draw_ring(canvas, 240, top + 8, 66, five, weekly, background)
            canvas.create_text(327, top + 22, text="● 5 giờ", anchor="w", fill="#2563eb", font=("Segoe UI", 9, "bold"))
            canvas.create_text(327, top + 45, text=five_text, anchor="w", fill="#13213a", font=("Segoe UI", 13, "bold"))
            canvas.create_text(400, top + 46, text=five_reset, anchor="w", fill="#64748b", font=("Segoe UI", 9))
            canvas.create_text(570, top + 22, text="● Tuần", anchor="w", fill="#11937e", font=("Segoe UI", 9, "bold"))
            canvas.create_text(570, top + 45, text=week_text, anchor="w", fill="#13213a", font=("Segoe UI", 13, "bold"))
            canvas.create_text(640, top + 46, text=week_reset, anchor="w", fill="#64748b", font=("Segoe UI", 9))
        canvas.configure(scrollregion=(0, 0, width, max(270, len(items) * 90 + 4)))
        canvas.yview_moveto(position)

    def select_card(self, event):
        index = int((self.account_canvas.canvasy(event.y) - 4) // 90)
        items = self.sorted_accounts()
        if 0 <= index < len(items):
            self.selected = items[index]["profile"]["id"]
            self.table.selection_set(self.selected)
            self.redraw()

    def on_select(self, event=None):
        selection = self.table.selection()
        if selection:
            self.selected = selection[0]
            self.update_mini()

    def chosen(self):
        return next((x for x in self.accounts if x["profile"]["id"] == self.selected), None)

    def refresh_selected(self):
        item = self.chosen()
        if not item:
            self.status.config(text="Hãy chọn một tài khoản.")
            return
        self.start_read(item)

    def refresh_all(self):
        self.start_read(self.desktop_item)
        for item in self.accounts:
            self.start_read(item)

    def choose_available(self):
        candidates = [(value["remaining"], uid) for uid, value in self.availability.items()
                      if value["eligible"] and value["remaining"] is not None and uid not in self.pending]
        if not candidates:
            self.status.config(text="Chưa có usage đủ điều kiện. Đăng nhập và đọc lại usage trước.")
            return
        _, uid = max(candidates)
        self.selected = uid
        self.table.selection_set(uid)
        self.table.see(uid)
        self.update_mini()
        self.status.config(text="Đã chọn tài khoản có mức còn lại thấp nhất giữa các cửa sổ cao nhất.")

    def start_read(self, item):
        uid = item["profile"]["id"]
        if uid in self.pending:
            return
        self.pending.add(uid)
        self.last_attempt[uid] = time.monotonic()
        self.usage.setdefault(uid, ("—", "—", "Đang đọc…"))
        self.redraw()
        threading.Thread(target=self.read_usage, args=(item,), daemon=True).start()

    def sync_listener(self):
        item = self.chosen()
        uid = item["profile"]["id"] if item else None
        if uid != self.watch_uid:
            if self.watch_stop:
                self.watch_stop.set()
            self.watch_uid = uid
            self.watch_ready = None
            self.next_watch = 0
        if uid and time.monotonic() >= self.next_watch:
            if self.watch_thread and self.watch_thread.is_alive():
                return
            self.watch_stop = threading.Event()
            self.watch_thread = threading.Thread(target=self.read_usage, args=(item, self.watch_stop), daemon=True)
            self.watch_thread.start()
            self.next_watch = time.monotonic() + 60

    def apply_notification(self, uid, params, snapshot, email, watch):
        if watch.is_set() or not isinstance(params, dict):
            return
        limits = (params.get("rateLimitsByLimitId") or {}).get("codex") or params.get("rateLimits")
        if not isinstance(limits, dict) or limits.get("limitId") not in (None, "codex"):
            return
        if not any(isinstance(limits.get(k), dict) for k in ("primary","secondary")):
            return
        previous = (snapshot.get("rateLimitsByLimitId") or {}).get("codex") or snapshot.get("rateLimits") or {}
        snapshot["rateLimits"] = {**previous, **limits}
        snapshot.pop("rateLimitsByLimitId", None)
        self.publish_limits(uid, snapshot, email, watch)

    def read_usage(self, item, watch=None):
        uid = item["profile"]["id"]
        proc = None
        try:
            home = (Path.home() / ".codex" if item.get("desktop") else
                    Path(self.call_bridge("resolveHome", uid)["home"]))
            if not home.is_absolute() or not home.is_dir():
                raise RuntimeError("Profile chưa sẵn sàng")
            env = os.environ.copy()
            env["CODEX_HOME"] = str(home)
            for key in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "CODEX_API_KEY", "ACCESS_TOKEN",
                        "CODEX_ACCESS_TOKEN", "OPENAI_ACCESS_TOKEN", "OPENAI_IDENTITY_TOKEN_FILE",
                        "OPENAI_IDENTITY_PROVIDER_CONFIG"):
                env.pop(key, None)
            command = [codex_executable(), "app-server", "--listen", "stdio://"]
            if not item.get("desktop"):
                command.extend(["-c", 'cli_auth_credentials_store="keyring"',
                                "-c", 'forced_login_method="chatgpt"'])
            proc = subprocess.Popen(command,
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    text=True, encoding="utf-8", env=env, creationflags=CREATE_NO_WINDOW)
            responses = queue.Queue()
            def reader():
                for line in proc.stdout:
                    try:
                        responses.put(json.loads(line))
                    except ValueError:
                        continue
                responses.put(None)
            threading.Thread(target=reader, daemon=True).start()
            initial_events = []
            def request(number, method, params):
                proc.stdin.write(json.dumps({"jsonrpc":"2.0", "id":number, "method":method, "params":params}) + "\n")
                proc.stdin.flush()
                while True:
                    result = responses.get(timeout=20)
                    if result is None:
                        raise RuntimeError("App-server đã đóng")
                    if watch is not None and result.get("method") == "account/rateLimits/updated":
                        initial_events.append(result.get("params"))
                    if result.get("id") == number:
                        if result.get("error"):
                            error = result["error"]
                            message = str(error.get("message", "")).lower()
                            if method == "account/read" and "refresh" in message and "revoked" in message:
                                raise RuntimeError("Phiên đã bị thu hồi, cần đăng nhập lại")
                            raise RuntimeError(f"{method} thất bại (mã {error.get('code', '?')})")
                        return result.get("result", {})
            request(1, "initialize", {"clientInfo":{"name":"usage-dashboard","title":"Usage Dashboard","version":"1.0.1"}, "capabilities":{}})
            proc.stdin.write(json.dumps({"jsonrpc":"2.0","method":"initialized","params":{}}) + "\n")
            proc.stdin.flush()
            account = request(2, "account/read", {"refreshToken":False})
            if not account.get("account"):
                raise RuntimeError("Cần đăng nhập profile")
            email = account["account"].get("email")
            if uid == "desktop":
                self.queue.put((uid, None, None, email))
                return
            data = request(3, "account/rateLimits/read", {"excludeResetCreditDetails":True})
            if watch is None:
                self.publish_limits(uid, data, email)
                return
            if watch.is_set():
                return
            self.watch_ready = watch
            for params in initial_events:
                self.apply_notification(uid, params, data, email, watch)
            while not watch.is_set():
                try:
                    notification = responses.get(timeout=.5)
                except queue.Empty:
                    continue
                if notification is None:
                    break
                if notification.get("method") == "account/rateLimits/updated":
                    self.apply_notification(uid, notification.get("params"), data, email, watch)
        except (OSError, RuntimeError, queue.Empty, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
            if watch is not None:
                return
            self.queue.put((uid, ("—", "—", "Không đọc được · " + ("hết thời gian" if isinstance(exc, queue.Empty) else str(exc))), None, None))
        finally:
            if watch is not None and self.watch_ready is watch:
                self.watch_ready = None
            if proc and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()

    def publish_limits(self, uid, data, email, watch=None):
        limits = (data.get("rateLimitsByLimitId") or {}).get("codex") or data.get("rateLimits") or {}
        def window(key):
            value = limits.get(key) or {}
            used = value.get("usedPercent")
            if not isinstance(used, (int, float)):
                return "—"
            remaining = max(0, min(100, 100 - used))
            stamp = value.get("resetsAt")
            when = datetime.fromtimestamp(stamp).strftime("%d/%m %H:%M") if isinstance(stamp, (int, float)) else ""
            return f"{remaining:g}% · {when}" if when else f"{remaining:g}%"
        windows = [limits.get(name) for name in ("primary", "secondary")]
        used = [value.get("usedPercent") for value in windows if isinstance(value, dict)
                and isinstance(value.get("usedPercent"), (int, float))]
        remaining = min(max(0, min(100, 100 - value)) for value in used) if used else None
        individual = limits.get("individualLimit") or {}
        individual_remaining = individual.get("remainingPercent")
        if isinstance(individual_remaining, (int, float)):
            remaining = min(remaining, individual_remaining) if remaining is not None else None
        allowed = data.get("ordinaryUsageAllowed") is not False and limits.get("spendControlReached") is not True
        eligible = allowed and remaining is not None and remaining > 0
        status = "Cập nhật " + datetime.now().strftime("%H:%M:%S")
        if not allowed:
            status = "Bị giới hạn usage hoặc chi tiêu"
        self.queue.put((uid, (window("primary"), window("secondary"), status),
                        {"remaining": remaining, "eligible": eligible,
                         "five_reset": (limits.get("primary") or {}).get("resetsAt"),
                         "week_reset": (limits.get("secondary") or {}).get("resetsAt")}, email, watch))

    def poll(self):
        while True:
            try:
                uid, result, availability, email, *source = self.queue.get_nowait()
            except queue.Empty:
                break
            watch = source[0] if source else None
            if watch is None:
                self.pending.discard(uid)
            elif watch.is_set() or uid != self.selected:
                continue
            else:
                self.event_count += 1
            if uid == "desktop":
                self.desktop_email = email
            else:
                self.usage[uid] = result
                if email:
                    self.account_emails[uid] = email
                else:
                    self.account_emails.pop(uid, None)
                if availability is not None:
                    self.availability[uid] = availability
                    if availability["remaining"] is not None:
                        self.last_success[uid] = datetime.now().strftime("%H:%M:%S")
                else:
                    self.availability.pop(uid, None)
            self.update_active_account()
            if self.selected is None and self.active_id:
                self.selected = self.active_id
            self.redraw()
        self.root.after(200, self.poll)

    def login(self):
        item = self.chosen()
        if not item:
            self.status.config(text="Hãy chọn một profile.")
            return
        if item.get("desktop"):
            self.status.config(text="Đăng nhập tài khoản desktop trong ứng dụng Codex.")
            return
        try:
            home = Path(self.call_bridge("resolveHome", item["profile"]["id"])["home"])
            executable = codex_executable()
        except (OSError, ValueError, RuntimeError, KeyError, subprocess.TimeoutExpired) as error:
            messagebox.showerror("Codex", str(error))
            return
        env = os.environ.copy()
        env["CODEX_HOME"] = str(home)
        for key in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "CODEX_API_KEY", "ACCESS_TOKEN",
                    "CODEX_ACCESS_TOKEN", "OPENAI_ACCESS_TOKEN", "OPENAI_IDENTITY_TOKEN_FILE",
                    "OPENAI_IDENTITY_PROVIDER_CONFIG"):
            env.pop(key, None)
        try:
            process = subprocess.Popen([executable, "-c", 'cli_auth_credentials_store="keyring"', "login"],
                                       cwd=str(Path.home()), env=env,
                                       creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
            self.status.config(text="Hoàn tất đăng nhập trong cửa sổ Codex.")
            self.root.after(1500, lambda: self.check_login(process, item["profile"]["id"]) )
        except OSError as exc:
            messagebox.showerror("Codex", str(exc))

    def check_login(self, process, uid):
        code = process.poll()
        if code is None:
            self.root.after(1500, lambda: self.check_login(process, uid))
            return
        item = next((entry for entry in self.accounts if entry["profile"]["id"] == uid), None)
        if item is not None and code == 0:
            self.start_read(item)
            self.status.config(text="Đăng nhập hoàn tất. Đang cập nhật usage.")
        elif code != 0:
            self.status.config(text="Đăng nhập chưa hoàn tất. Hãy thử lại.")

    def minimize(self):
        self.root.withdraw()
        if self.mini is None or not self.mini.winfo_exists():
            self.mini = tk.Toplevel(self.root)
            self.mini.title("Codex Usage")
            self.mini.attributes("-topmost", True)
            self.mini.geometry("410x185")
            self.mini.protocol("WM_DELETE_WINDOW", self.root.destroy)
            body = tk.Frame(self.mini, bg="#f5f7fb", padx=12, pady=10)
            body.pack(fill="both", expand=True)
            self.mini_canvas = tk.Canvas(body, width=100, height=100, bg="#f5f7fb", highlightthickness=0)
            self.mini_canvas.grid(row=0, column=0, rowspan=3, padx=(0, 12), sticky="nw")
            self.mini_name = tk.Label(body, bg="#f5f7fb", fg="#13213a", font=("Segoe UI", 11, "bold"), anchor="w")
            self.mini_name.grid(row=0, column=1, sticky="w")
            self.mini_five = tk.Label(body, bg="#f5f7fb", fg="#2563eb", font=("Segoe UI", 9), anchor="w")
            self.mini_five.grid(row=1, column=1, sticky="w")
            self.mini_week = tk.Label(body, bg="#f5f7fb", fg="#11937e", font=("Segoe UI", 9), anchor="w")
            self.mini_week.grid(row=2, column=1, sticky="w")
            self.mini_status = tk.Label(body, bg="#f5f7fb", fg="#64748b", font=("Segoe UI", 8), anchor="w")
            self.mini_status.grid(row=3, column=0, columnspan=2, sticky="w")
            buttons = ttk.Frame(body)
            buttons.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(6, 0))
            ttk.Button(buttons, text="Mở dashboard", command=self.restore).pack(side="left")
            ttk.Button(buttons, text="Làm mới", command=self.refresh_selected).pack(side="right")
        self.update_mini()
        self.mini.deiconify()

    def update_mini(self):
        if self.mini is None or not self.mini.winfo_exists():
            return
        item = self.chosen()
        row = self.usage.get(self.selected, ("—", "—", "Chưa đọc")) if item else ("—", "—", "Chưa chọn tài khoản")
        five, five_text, five_reset = self.usage_parts(row[0])
        weekly, week_text, week_reset = self.usage_parts(row[1])
        self.mini_canvas.delete("all")
        self.draw_ring(self.mini_canvas, 7, 7, 84, five, weekly, "#f5f7fb")
        self.mini_name.config(text=item["profile"].get("displayName", "") if item else "Chọn tài khoản")
        self.mini_five.config(text=f"● 5 giờ   {five_text}   ·   {five_reset}")
        self.mini_week.config(text=f"● Tuần    {week_text}   ·   {week_reset}")
        self.mini_status.config(text=row[2])

    def restore(self):
        if self.mini:
            self.mini.withdraw()
        self.root.deiconify()
        self.root.lift()

    def run(self):
        if "--mini" in sys.argv:
            self.minimize()
        self.root.mainloop()

if __name__ == "__main__":
    Dashboard().run()
