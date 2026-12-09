import json
import queue
import sys
import threading
import time
import tkinter as tk
import dashboard

sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
sys.stdin.reconfigure(encoding="utf-8")
app = dashboard.Dashboard()
app.root.withdraw()
incoming = queue.Queue()
status_override = ""
desktop_check = None

def read_commands():
    for line in sys.stdin:
        try:
            incoming.put(json.loads(line))
        except json.JSONDecodeError:
            continue
    incoming.put({"action": "quit"})

threading.Thread(target=read_commands, daemon=True).start()

def state():
    accounts = []
    for item in app.sorted_accounts():
        uid = item["profile"]["id"]
        row = app.usage.get(uid, ("—", "—", "Chưa đọc"))
        accounts.append({"id": uid, "name": item["profile"].get("displayName", ""),
                         "five": row[0], "week": row[1], "status": row[2],
                         "updated": app.last_success.get(uid),
                         "desktop": uid == app.active_id,
                         "eligible": app.availability.get(uid, {}).get("eligible", False),
                         "fiveReset": app.availability.get(uid, {}).get("five_reset"),
                         "weekReset": app.availability.get(uid, {}).get("week_reset")})
    return {"listenerReady": app.watch_ready is not None, "eventCount": app.event_count, "accounts": accounts, "selected": app.selected,
            "status": status_override or app.status.cget("text"),
            "sort": app.sort_column, "descending": app.sort_descending}

def send():
    print(json.dumps({"type": "state", "data": state()}, ensure_ascii=False), flush=True)

def handle(message):
    global status_override, desktop_check
    action = message.get("action")
    uid = message.get("id")
    status_override = ""
    previous = app.selected
    if action == "select":
        app.selected = uid if any(x["profile"]["id"] == uid for x in app.accounts) else None
        app.redraw()
    elif action == "refresh":
        app.refresh_all()
    elif action == "refreshSelected":
        app.refresh_selected()
    elif action == "sort":
        if message.get("column") in ("name", "five", "weekly", "state"):
            app.sort_by(message["column"])
    elif action == "choose":
        app.choose_available()
    elif action == "verifyDesktop":
        target = next((item for item in app.accounts if item["profile"]["id"] == uid), None)
        if target:
            app.account_emails.pop(uid, None)
            app.desktop_email = None
            app.start_read(target)
            app.start_read(app.desktop_item)
            desktop_check = (uid, time.monotonic() + 90)
            status_override = "Đang đối chiếu danh tính đăng nhập cục bộ…"
    elif action == "login":
        app.login()
    elif action in ("add", "rename", "remove"):
        name = message.get("name", "")
        if action == "add":
            result = app.account_command("add", name=name)
            if result:
                app.selected = result["id"]
                app.redraw()
                app.start_read(app.chosen())
                status_override = "Đã thêm user. Đăng nhập để đọc usage."
        elif app.chosen() and app.selected:
            result = app.account_command(action, app.selected, name)
            if result:
                if action == "remove":
                    app.selected = None
                app.redraw()
                status_override = "Đã cập nhật catalog dùng chung."
    elif action == "quit":
        app.root.destroy()
        raise SystemExit
    if action in ("select", "choose") and app.selected and app.selected != previous:
        app.refresh_selected()
    send()

last = ""
def pump():
    global last, status_override, desktop_check
    try:
        while True:
            try:
                handle(incoming.get_nowait())
            except queue.Empty:
                break
        if desktop_check:
            uid, deadline = desktop_check
            if not ({"desktop", uid} & app.pending) or time.monotonic() >= deadline:
                profile = app.account_emails.get(uid)
                desktop = app.desktop_email
                if profile and desktop and profile.casefold() == desktop.casefold():
                    status_override = "Đăng nhập cục bộ khớp tài khoản đã chọn. Kiểm tra tài khoản trong Desktop rồi mở lại chat."
                else:
                    status_override = "Chưa xác minh được tài khoản đã chọn trong đăng nhập cục bộ."
                desktop_check = None
        app.sync_listener()
        current = json.dumps(state(), ensure_ascii=False, sort_keys=True)
        if current != last:
            last = current
            send()
        app.root.after(250, pump)
    except Exception as error:
        print(json.dumps({"type": "error", "message": str(error)}, ensure_ascii=False), flush=True)
        app.root.after(1000, pump)

app.root.after(50, pump)
app.root.mainloop()
