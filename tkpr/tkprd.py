#!/usr/bin/env python3
# /usr/local/bin/tkprd

# tkpr - Parental control for Devuan (no systemd)
# Copyright (C) 2024  tkpr contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public
# License along with this program.  If not, see
# <https://www.gnu.org/licenses/>.

import os, sys, time, json, socket, signal, subprocess, datetime, threading, re
import pwd, grp

CONF = "/etc/tkpr/tkpr.conf"
SOCK = "/run/tkpr.sock"
STATE_FILE = "/var/lib/tkpr/state.json"
LOG = "/var/log/tkprd.log"

def log(msg):
    with open(LOG, "a") as f:
        f.write(f"{datetime.datetime.now().isoformat()} {msg}\n")

def load_conf():
    rules = []
    try:
        with open(CONF) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"): continue
                parts = line.split(":")
                if len(parts) < 7: continue
                times, users, maxidle, maxday, warn, notify, extra = parts[:7]
                rules.append({
                    "times": times, "users": users.split(","),
                    "maxidle": int(maxidle), "maxday": int(maxday),
                    "warn": max(1, int(warn)), "notify": int(notify),
                    "extra": int(extra)
                })
    except FileNotFoundError:
        pass
    return rules

def save_conf(rules):
    lines = ["# TIMES:USERS:MAXIDLE:MAXDAY:WARN:NOTIFY:EXTRA\n"]
    for r in rules:
        lines.append(f"{r['times']}:{','.join(r['users'])}:{r['maxidle']}:{r['maxday']}:{r['warn']}:{r['notify']}:{r['extra']}\n")
    with open(CONF, "w") as f:
        f.writelines(lines)

def load_state():
    try:
        with open(STATE_FILE) as f: return json.load(f)
    except: return {"date": "", "usage": {}}

def save_state(s):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, "w") as f: json.dump(s, f)

# --- utmp ---
def get_logged_in_users():
    users = set()
    try:
        import utmp
        for u in utmp.UtmpFile():
            if u.ut_type == utmp.USER_PROCESS:
                users.add(u.ut_user)
    except ImportError:
        try:
            out = subprocess.check_output(["who"], text=True)
            for line in out.splitlines():
                if line.strip(): users.add(line.split()[0])
        except: pass
    return users

def get_display_env(username):
    """Найти DISPLAY и XAUTHORITY для пользователя."""
    try:
        uid = pwd.getpwnam(username).pw_uid
    except KeyError:
        return None
    # Ищем процесс сеанса (xfce4-session, lightdm, startxfce4)
    for pid in os.listdir("/proc"):
        if not pid.isdigit(): continue
        try:
            if os.stat(f"/proc/{pid}").st_uid != uid: continue
            cmdline = open(f"/proc/{pid}/cmdline", "rb").read().replace(b"\x00", b" ").decode(errors="ignore")
            if any(k in cmdline for k in ["xfce4-session", "startxfce4", "lightdm", "slim", "Xorg"]):
                environ = open(f"/proc/{pid}/environ", "rb").read().split(b"\x00")
                env = {}
                for e in environ:
                    if b"=" in e:
                        k, v = e.split(b"=", 1)
                        env[k.decode()] = v.decode(errors="ignore")
                if "DISPLAY" in env and "XAUTHORITY" in env:
                    return env
        except: pass
    return None

def get_idle_minutes(username):
    env = get_display_env(username)
    if not env: return None
    try:
        out = subprocess.check_output(
            ["runuser", "-u", username, "--", "xprintidle"],
            env={**os.environ, "DISPLAY": env["DISPLAY"], "XAUTHORITY": env["XAUTHORITY"]},
            timeout=5, stderr=subprocess.DEVNULL
        )
        return int(out.strip()) / 60000.0
    except: return None

# --- Schedule matching ---
DAYS = ["Mo","Tu","We","Th","Fr","Sa","Su"]

def match_times(times_str, now):
    dow = now.weekday()
    day_abbr = DAYS[dow]
    parts = times_str.split()
    if not parts: return False
    days_part = parts[0]
    if days_part == "Al": day_ok = True
    elif days_part == "Wk": day_ok = dow < 5
    else: day_ok = day_abbr in days_part.split(",")
    if not day_ok: return False
    if len(parts) == 1: return True
    # check intervals
    for iv in parts[1].split(","):
        try:
            start, end = iv.split("-")
            sh, sm = map(int, start.split(":"))
            eh, em = map(int, end.split(":"))
            t = now.hour * 60 + now.minute
            if sh * 60 + sm <= t <= eh * 60 + em:
                return True
        except: pass
    return False

def find_rule(username, now):
    for r in load_conf():
        if username in r["users"] or "*" in r["users"]:
            if match_times(r["times"], now):
                return r
    return None

# --- Notification / termination ---
def send_notify(username, title, msg):
    env = get_display_env(username)
    if not env: return
    try:
        subprocess.run(
            ["runuser", "-u", username, "--", "notify-send", "-t", "8000", title, msg],
            env={**os.environ, "DISPLAY": env["DISPLAY"], "XAUTHORITY": env["XAUTHORITY"]},
            timeout=10, stderr=subprocess.DEVNULL
        )
    except: pass

def terminate_session(username):
    log(f"TERMINATING {username}")
    # Отправляем агенту команду на показ диалога, если он жив
    send_notify(username, "Время вышло", "Сеанс будет завершён.")
    time.sleep(2)
    try:
        subprocess.run(["pkill", "-TERM", "-u", username], timeout=10)
        time.sleep(2)
        subprocess.run(["pkill", "-KILL", "-u", username], timeout=10)
    except: pass

# --- Main loop ---
def main_loop():
    state = load_state()
    last_notify = {}
    warned = set()

    while True:
        now = datetime.datetime.now()
        today = now.strftime("%Y-%m-%d")
        if state.get("date") != today:
            state = {"date": today, "usage": {}}
            save_state(state)
            # Сброс EXTRA в конфиге
            rules = load_conf()
            for r in rules: r["extra"] = 0
            save_conf(rules)

        logged = get_logged_in_users()
        rules = load_conf()

        for r in rules:
            for user in r["users"]:
                if user == "*": continue
                if user not in logged:
                    continue
                usage = state["usage"].get(user, 0)
                # Дневной лимит
                if r["maxday"] > 0 and usage >= r["maxday"] + r["extra"]:
                    if user not in warned:
                        send_notify(user, "Лимит времени", f"Дневной лимит исчерпан. Выход через {r['warn']} мин.")
                        warned.add(user)
                        threading.Timer(r["warn"] * 60, lambda u=user: terminate_session(u)).start()
                    continue
                # Idle
                if r["maxidle"] > 0:
                    idle = get_idle_minutes(user)
                    if idle is not None and idle >= r["maxidle"]:
                        if user not in warned:
                            send_notify(user, "Бездействие", f"Сеанс будет завершён через {r['warn']} мин.")
                            warned.add(user)
                            threading.Timer(r["warn"] * 60, lambda u=user: terminate_session(u)).start()
                        continue
                # Периодические уведомления
                if r["notify"] > 0 and r["maxday"] > 0:
                    last = last_notify.get(user, 0)
                    if time.time() - last >= r["notify"] * 60:
                        remain = r["maxday"] + r["extra"] - usage
                        send_notify(user, "Осталось времени", f"{int(remain)} мин.")
                        last_notify[user] = time.time()
                # Инкремент использования (только если сеанс активен)
                state["usage"][user] = usage + 1
                warned.discard(user)  # если время добавили, снимаем предупреждение

        save_state(state)
        time.sleep(60)

# --- Socket server for GUI/CLI ---
def socket_server():
    try: os.unlink(SOCK)
    except: pass
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(SOCK)
    os.chmod(SOCK, 0o660)
    try: os.chown(SOCK, 0, grp.getgrnam("parents").gr_gid)
    except: pass
    srv.listen(5)
    while True:
        conn, _ = srv.accept()
        try:
            data = conn.recv(4096).decode()
            req = json.loads(data)
            cmd = req.get("cmd")
            resp = {"ok": False}
            if cmd == "list":
                rules = load_conf()
                state = load_state()
                users = []
                for r in rules:
                    for u in r["users"]:
                        if u == "*": continue
                        users.append({"user": u, "usage": state["usage"].get(u, 0),
                                      "maxday": r["maxday"], "extra": r["extra"],
                                      "notify": r["notify"], "warn": r["warn"], "maxidle": r["maxidle"]})
                resp = {"ok": True, "users": users}
            elif cmd == "add_extra":
                user = req["user"]; mins = req["minutes"]
                rules = load_conf()
                for r in rules:
                    if user in r["users"]:
                        r["extra"] += mins
                save_conf(rules)
                resp = {"ok": True}
            elif cmd == "set_notify":
                user = req["user"]; val = req["value"]
                rules = load_conf()
                for r in rules:
                    if user in r["users"]: r["notify"] = val
                save_conf(rules)
                resp = {"ok": True}
            conn.send(json.dumps(resp).encode())
        except Exception as e:
            try: conn.send(json.dumps({"ok": False, "error": str(e)}).encode())
            except: pass
        finally:
            conn.close()

if __name__ == "__main__":
    os.makedirs("/var/lib/tkpr", exist_ok=True)
    log("tkprd started")
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))
    threading.Thread(target=socket_server, daemon=True).start()
    main_loop()
