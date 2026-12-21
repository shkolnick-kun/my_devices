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
import struct
import pwd, grp

# --- i18n package path ---
def _setup_path():
    try:
        import i18n  # noqa: F401
        return
    except ImportError:
        pass
    for p in ("/usr/local/lib/tkpr",):
        if p not in sys.path:
            sys.path.insert(0, p)
    try:
        import i18n  # noqa: F401
    except ImportError:
        sys.stderr.write(
            "tkpr: cannot find the 'i18n' package. "
            "Install it to /usr/local/lib/tkpr/i18n or run from the repository.\n"
        )
        sys.exit(1)

_setup_path()
from i18n import translation, get_user_lang

CONF = "/etc/tkpr/tkpr.conf"
SOCK = "/run/tkpr.sock"
STATE_FILE = "/var/lib/tkpr/state.json"
LOG = "/var/log/tkprd.log"

TICK = 10             # seconds between main loop iterations
USAGE_TICK = 60       # seconds between usage increments
FORBIDDEN_GRACE = 20  # seconds before terminating a session in forbidden time

CONF_LOCK = threading.RLock()

# --- Logging ---
def log(msg):
    try:
        with open(LOG, "a") as f:
            f.write(f"{datetime.datetime.now().isoformat()} {msg}\n")
    except Exception:
        pass

# --- Parents group helpers ---
_PARENTS_GID = None
_PARENTS_GID_DONE = False

def _get_parents_gid():
    global _PARENTS_GID, _PARENTS_GID_DONE
    if not _PARENTS_GID_DONE:
        try:
            _PARENTS_GID = grp.getgrnam("parents").gr_gid
        except KeyError:
            _PARENTS_GID = None
            log("_get_parents_gid: group 'parents' not found")
        _PARENTS_GID_DONE = True
    return _PARENTS_GID

def _is_parent(username):
    if not username or not isinstance(username, str):
        return False
    parents_gid = _get_parents_gid()
    if parents_gid is None:
        return False
    try:
        p = pwd.getpwnam(username)
    except KeyError:
        return False
    return parents_gid in os.getgrouplist(p.pw_name, p.pw_gid)

# --- Config (read-only for the daemon) ---
def load_conf():
    rules = []
    try:
        with open(CONF) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = line.split(":")
                if len(parts) < 6:
                    log(f"load_conf: too few fields, skipped: {line!r}")
                    continue
                if len(parts) > 6:
                    log(f"load_conf: extra fields ignored: {line!r}")
                times, users, maxidle, maxday, warn, notify = parts[:6]
                try:
                    rules.append({
                        "times": times,
                        "users": [u.strip() for u in users.split(",")],
                        "maxidle": int(maxidle),
                        "maxday": int(maxday),
                        "warn": max(1, int(warn)),
                        "notify": int(notify),
                    })
                except ValueError:
                    log(f"load_conf: bad line skipped: {line!r}")
    except FileNotFoundError:
        pass
    return rules

# --- Config write helpers ---
def _split_conf_line(line):
    parts = line.split(":")
    if len(parts) < 6:
        return None
    return [p.strip() for p in parts[:6]]

def _format_conf_line(times, users, maxidle, maxday, warn, notify):
    return f"{times}:{users}:{maxidle}:{maxday}:{warn}:{notify}"

def _read_conf_raw():
    try:
        with open(CONF) as f:
            return f.readlines()
    except FileNotFoundError:
        return []

def _write_conf_raw(lines):
    os.makedirs(os.path.dirname(CONF), exist_ok=True)
    tmp = CONF + ".tmp"
    with open(tmp, "w") as f:
        f.writelines(lines)
    os.replace(tmp, CONF)

def build_times(days, intervals):
    if days == "Al":
        days_part = "Al"
    elif days == "Wk":
        days_part = "Wk"
    elif isinstance(days, list) and days:
        bad = [d for d in days if d not in DAYS]
        if bad:
            return None, f"unknown day(s): {bad}"
        ordered = [d for d in DAYS if d in days]
        days_part = ",".join(ordered)
    else:
        return None, "days must be 'Al', 'Wk' or a non-empty list"

    if not intervals:
        return days_part, None

    iv_parts = []
    for iv in intervals:
        if not (isinstance(iv, (list, tuple)) and len(iv) == 2):
            return None, f"bad interval: {iv!r}"
        s, e = int(iv[0]), int(iv[1])
        if not (0 <= s < 1440 and 0 <= e <= 1440 and s < e):
            return None, f"bad interval bounds: {s}-{e}"
        iv_parts.append(f"{s // 60:02d}{s % 60:02d}-{e // 60:02d}{e % 60:02d}")
    return days_part + " " + ",".join(iv_parts), None

def validate_rule_fields(maxidle, maxday, warn, notify):
    for name, val in (("maxidle", maxidle), ("maxday", maxday),
                      ("warn", warn), ("notify", notify)):
        try:
            n = int(val)
        except (TypeError, ValueError):
            return f"{name} must be an integer"
        if n < 0:
            return f"{name} must be >= 0"
    if int(warn) < 1:
        return "warn must be >= 1"
    return None

def parse_times_struct(times_str):
    parts = times_str.split()
    if not parts:
        return "Al", []
    days_part = parts[0]
    if days_part in ("Al", "Wk"):
        days = days_part
    else:
        days = [d for d in days_part.split(",") if d in DAYS]
    intervals = []
    if len(parts) > 1:
        for iv in parts[1].split(","):
            m = re.fullmatch(r"(\d{2})(\d{2})-(\d{2})(\d{2})", iv)
            if not m:
                continue
            sh, sm, eh, em = map(int, m.groups())
            if 0 <= sh < 24 and 0 <= sm < 60 and 0 <= eh < 24 and 0 <= em < 60:
                intervals.append([sh * 60 + sm, eh * 60 + em])
    return days, intervals

def _days_cover(day_spec, dow):
    if day_spec == "Al":
        return True
    if day_spec == "Wk":
        return dow < 5
    return DAYS[dow] in day_spec

def _rule_covers_day(r, dow):
    days, _ = parse_times_struct(r["times"])
    return _days_cover(days, dow)

def get_rules_from_conf(username):
    rules = load_conf()
    explicit = [r for r in rules if username in r["users"]]
    if explicit:
        source = explicit
        is_wc = False
    else:
        source = [r for r in rules if "*" in r["users"]]
        is_wc = True
    result = []
    for r in source:
        days, intervals = parse_times_struct(r["times"])
        result.append({
            "days": days,
            "intervals": intervals,
            "maxidle": r["maxidle"],
            "maxday": r["maxday"],
            "warn": r["warn"],
            "notify": r["notify"],
            "is_wildcard": is_wc,
        })
    return result

def set_rules_in_conf(username, rules):
    built = []
    for i, r in enumerate(rules):
        err = validate_rule_fields(r.get("maxidle", 0), r.get("maxday", 0),
                                   r.get("warn", 5), r.get("notify", 0))
        if err:
            return None, f"rule {i}: {err}"
        times, err = build_times(r.get("days"), r.get("intervals") or [])
        if err:
            return None, f"rule {i}: {err}"
        built.append(_format_conf_line(
            times, username,
            int(r.get("maxidle", 0)), int(r.get("maxday", 0)),
            int(r.get("warn", 5)), int(r.get("notify", 0))) + "\n")

    with CONF_LOCK:
        lines = _read_conf_raw()
        out = []
        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                out.append(line)
                continue
            fields = _split_conf_line(line)
            if fields is None:
                out.append(line)
                continue
            users = [u.strip() for u in fields[1].split(",") if u.strip()]
            if username in users:
                users = [u for u in users if u != username]
                if users:
                    fields[1] = ",".join(users)
                    out.append(_format_conf_line(*fields) + "\n")
            else:
                out.append(line)
        if out and not out[-1].endswith("\n"):
            out[-1] += "\n"
        out.extend(built)
        _write_conf_raw(out)
    return [b.split(":")[0] for b in built], None

def delete_rules_in_conf(username):
    with CONF_LOCK:
        lines = _read_conf_raw()
        out = []
        removed = False
        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                out.append(line)
                continue
            fields = _split_conf_line(line)
            if fields is None:
                out.append(line)
                continue
            users = [u.strip() for u in fields[1].split(",") if u.strip()]
            if username in users:
                removed = True
                users = [u for u in users if u != username]
                if users:
                    fields[1] = ",".join(users)
                    out.append(_format_conf_line(*fields) + "\n")
            else:
                out.append(line)
        if removed:
            _write_conf_raw(out)
        return removed

def get_wildcard_rules_from_conf():
    rules = load_conf()
    result = []
    for r in rules:
        if "*" in r["users"]:
            days, intervals = parse_times_struct(r["times"])
            result.append({
                "days": days,
                "intervals": intervals,
                "maxidle": r["maxidle"],
                "maxday": r["maxday"],
                "warn": r["warn"],
                "notify": r["notify"],
                "is_wildcard": True,
            })
    return result

def set_wildcard_rules_in_conf(rules):
    built = []
    for i, r in enumerate(rules):
        err = validate_rule_fields(r.get("maxidle", 0), r.get("maxday", 0),
                                   r.get("warn", 5), r.get("notify", 0))
        if err:
            return None, f"rule {i}: {err}"
        times, err = build_times(r.get("days"), r.get("intervals") or [])
        if err:
            return None, f"rule {i}: {err}"
        built.append(_format_conf_line(
            times, "*",
            int(r.get("maxidle", 0)), int(r.get("maxday", 0)),
            int(r.get("warn", 5)), int(r.get("notify", 0))) + "\n")

    with CONF_LOCK:
        lines = _read_conf_raw()
        out = []
        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                out.append(line)
                continue
            fields = _split_conf_line(line)
            if fields is None:
                out.append(line)
                continue
            users = [u.strip() for u in fields[1].split(",") if u.strip()]
            if "*" in users:
                users = [u for u in users if u != "*"]
                if users:
                    fields[1] = ",".join(users)
                    out.append(_format_conf_line(*fields) + "\n")
            else:
                out.append(line)
        if out and not out[-1].endswith("\n"):
            out[-1] += "\n"
        out.extend(built)
        _write_conf_raw(out)
    return [b.split(":")[0] for b in built], None

def list_system_users():
    """All system users except members of the 'parents' group."""
    rules = load_conf()
    explicit_users = set()
    has_wildcard_rule = False
    for r in rules:
        for u in r["users"]:
            if u == "*":
                has_wildcard_rule = True
            else:
                explicit_users.add(u)

    result = []
    seen = set()
    for p in pwd.getpwall():
        if p.pw_uid < 1000:
            continue
        if p.pw_shell.endswith("nologin") or p.pw_shell.endswith("false"):
            continue
        if _is_parent(p.pw_name):
            continue
        seen.add(p.pw_name)
        display = (p.pw_gecos or "").split(",")[0].strip() or p.pw_name
        has_rule = p.pw_name in explicit_users
        result.append({
            "user": p.pw_name,
            "display": display,
            "has_rule": has_rule,
            "is_wildcard": (not has_rule) and has_wildcard_rule,
        })

    for u in explicit_users:
        if u in seen:
            continue
        try:
            p = pwd.getpwnam(u)
        except KeyError:
            continue
        if _is_parent(u):
            continue
        display = (p.pw_gecos or "").split(",")[0].strip() or p.pw_name
        result.append({
            "user": u,
            "display": display,
            "has_rule": True,
            "is_wildcard": False,
        })

    result.sort(key=lambda x: x["user"])
    return result

# --- State store (thread-safe) ---
class StateStore:
    def __init__(self, path):
        self._path = path
        self._lock = threading.RLock()
        self._state = {"date": datetime.date.today().isoformat(), "users": {}}
        self._dirty = False

    def _load_locked(self):
        try:
            with open(self._path) as f:
                data = json.load(f)
        except Exception:
            data = {}
        today = datetime.date.today().isoformat()
        if data.get("date") != today:
            data = {"date": today, "users": {}}
        data.setdefault("users", {})
        if "usage" in data:
            for u, v in data.pop("usage", {}).items():
                data["users"].setdefault(u, {})["usage"] = v
        for u in data["users"].values():
            u["terminating"] = False
        return data

    def _save_locked(self):
        os.makedirs(os.path.dirname(self._path), exist_ok=True)
        tmp = self._path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self._state, f)
        os.replace(tmp, self._path)
        self._dirty = False

    def _user_locked(self, username):
        u = self._state["users"].setdefault(username, {})
        u.setdefault("usage", 0)
        u.setdefault("extra", 0)
        u.setdefault("last_notify", 0)
        u.setdefault("last_usage_tick", time.time())
        u.setdefault("forbidden_since", 0)
        u.setdefault("terminating", False)
        return u

    def load(self):
        with self._lock:
            self._state = self._load_locked()
            return self

    def flush(self, force=False):
        with self._lock:
            if self._dirty or force:
                self._save_locked()

    def reset_day(self, today):
        with self._lock:
            if self._state.get("date") != today:
                self._state = {"date": today, "users": {}}
                self._dirty = True
                return True
            return False

    def get_user(self, username):
        with self._lock:
            u = self._user_locked(username)
            return dict(u)

    def update(self, username, **fields):
        with self._lock:
            u = self._user_locked(username)
            changed = False
            for k, v in fields.items():
                if u.get(k) != v:
                    u[k] = v
                    changed = True
            if changed:
                self._dirty = True

    def add_extra(self, username, minutes):
        with self._lock:
            u = self._user_locked(username)
            u["extra"] = max(0, u["extra"] + minutes)
            u["last_notify"] = 0
            self._dirty = True
            return u["extra"]

    def claim_terminate(self, username):
        with self._lock:
            u = self._user_locked(username)
            if u["terminating"]:
                return False
            u["terminating"] = True
            self._dirty = True
            return True

    def snapshot(self):
        with self._lock:
            return json.loads(json.dumps(self._state))

# --- utmp ---
def get_logged_in_users():
    users = set()
    try:
        import utmp
        from UTMPCONST import USER_PROCESS
        rec = utmp.UtmpRecord()
        rec.setutent()
        while True:
            entry = rec.getutent_dict()
            if not entry:
                break
            if entry.get("ut_type") == USER_PROCESS:
                name = entry.get("ut_user")
                if name:
                    users.add(name)
        rec.endutent()
    except Exception:
        try:
            out = subprocess.check_output(["who"], text=True)
            for line in out.splitlines():
                if line.strip():
                    name = line.split()[0]
                    if name:
                        users.add(name)
        except Exception:
            pass
    return users

# --- Session environment ---
def get_user_env(username):
    """Вернуть словарь окружения графической сессии пользователя
    или None. Используется для DISPLAY/XAUTHORITY/DBUS и для языка."""
    try:
        uid = pwd.getpwnam(username).pw_uid
    except KeyError:
        return None

    best = None
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            if os.stat(f"/proc/{pid}").st_uid != uid:
                continue
            raw = open(f"/proc/{pid}/environ", "rb").read()
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
        env = {}
        for item in raw.split(b"\x00"):
            if b"=" in item:
                k, v = item.split(b"=", 1)
                env[k.decode(errors="ignore")] = v.decode(errors="ignore")
        if "DISPLAY" in env and "XAUTHORITY" in env:
            candidate = {
                "DISPLAY": env["DISPLAY"],
                "XAUTHORITY": env["XAUTHORITY"],
                "DBUS_SESSION_BUS_ADDRESS": env.get("DBUS_SESSION_BUS_ADDRESS", ""),
                "LANG": env.get("LANG", ""),
                "LC_ALL": env.get("LC_ALL", ""),
                "LC_MESSAGES": env.get("LC_MESSAGES", ""),
                "LANGUAGE": env.get("LANGUAGE", ""),
            }
            if candidate["DBUS_SESSION_BUS_ADDRESS"]:
                return candidate
            if best is None:
                best = candidate
    return best

def get_display_env(username):
    env = get_user_env(username)
    if not env:
        return None
    return {
        "DISPLAY": env["DISPLAY"],
        "XAUTHORITY": env["XAUTHORITY"],
        "DBUS_SESSION_BUS_ADDRESS": env.get("DBUS_SESSION_BUS_ADDRESS", ""),
    }

def get_idle_minutes(username):
    env = get_display_env(username)
    if not env:
        return None
    try:
        out = subprocess.check_output(
            ["runuser", "-u", username, "--", "xprintidle"],
            env={**os.environ, "DISPLAY": env["DISPLAY"], "XAUTHORITY": env["XAUTHORITY"]},
            timeout=5, stderr=subprocess.DEVNULL,
        )
        return int(out.strip()) / 60000.0
    except Exception:
        return None

# --- Schedule ---
DAYS = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]

def parse_times(times_str, now):
    parts = times_str.split()
    if not parts:
        return None
    dow = now.weekday()
    days_part = parts[0]
    if days_part == "Al":
        day_ok = True
    elif days_part == "Wk":
        day_ok = dow < 5
    else:
        day_ok = DAYS[dow] in days_part.split(",")
    if not day_ok:
        return []
    if len(parts) == 1:
        return [(0, 24 * 60 - 1)]
    intervals = []
    for iv in parts[1].split(","):
        try:
            start, end = iv.split("-")
            sh, sm = int(start[:2]), int(start[2:])
            eh, em = int(end[:2]), int(end[2:])
            if not (0 <= sh < 24 and 0 <= sm < 60 and 0 <= eh < 24 and 0 <= em < 60):
                continue
            intervals.append((sh * 60 + sm, eh * 60 + em))
        except Exception:
            continue
    return intervals

def match_intervals(intervals, now):
    t = now.hour * 60 + now.minute
    current = None
    nxt = None
    for (s, e) in intervals:
        if s <= t <= e:
            current = (s, e)
        elif s > t and (nxt is None or s < nxt):
            nxt = s
    return current, nxt

def find_rule(rules, username, now):
    if _is_parent(username):
        return None, None, None, False

    dow = now.weekday()
    explicit = [r for r in rules if username in r["users"]]
    wildcard = [r for r in rules if "*" in r["users"]]

    explicit_today = [r for r in explicit if _rule_covers_day(r, dow)]
    if explicit_today:
        candidates = explicit_today
    else:
        candidates = wildcard

    first_forbidden = None
    nearest_start = None
    for r in candidates:
        intervals = parse_times(r["times"], now)
        if intervals is None:
            continue
        if not intervals:
            if first_forbidden is None:
                first_forbidden = r
            continue
        cur, nxt = match_intervals(intervals, now)
        if cur is not None:
            return r, cur, nxt, True
        if nxt is not None:
            if nearest_start is None or nxt < nearest_start:
                nearest_start = nxt
        if first_forbidden is None:
            first_forbidden = r

    if first_forbidden is not None:
        return first_forbidden, None, nearest_start, True
    return None, None, None, False

# --- Notifications / termination ---
def send_notify(username, title, msg):
    env = get_display_env(username)
    if not env:
        log(f"send_notify: no display env for {username}")
        return False
    try:
        uid = pwd.getpwnam(username).pw_uid
    except KeyError:
        log(f"send_notify: unknown user {username}")
        return False
    dbus_addr = env.get("DBUS_SESSION_BUS_ADDRESS") or f"unix:path=/run/user/{uid}/bus"
    notify_env = {
        **os.environ,
        "DISPLAY": env["DISPLAY"],
        "XAUTHORITY": env["XAUTHORITY"],
        "DBUS_SESSION_BUS_ADDRESS": dbus_addr,
    }
    try:
        result = subprocess.run(
            ["runuser", "-u", username, "--",
             "notify-send", "-a", "tkpr", "-t", "8000", title, msg],
            env=notify_env, timeout=10,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        if result.returncode != 0:
            log(f"send_notify: notify-send rc={result.returncode} "
                f"stderr={result.stderr.strip()!r} user={username}")
            return False
        return True
    except subprocess.TimeoutExpired:
        log(f"send_notify: timeout for {username}")
        return False
    except Exception as e:
        log(f"send_notify: exception for {username}: {e!r}")
        return False

def notify_user(username, event, **kw):
    """Локализованное уведомление пользователю.

    event: 'time_is_up_terminate', 'idle_warn', 'idle_terminate',
           'forbidden', 'interval_warn', 'quota_warn', 'periodic'
    """
    env = get_user_env(username)
    lang = get_user_lang(env) if env else None
    trans = translation(lang)
    _ = trans.gettext

    if event == "time_is_up_terminate":
        title = _("Time is up")
        msg = _("The session will be terminated.")
    elif event == "idle_warn":
        title = _("Idle")
        msg = _("Session will end in %(warn)d min.") % {"warn": kw["warn"]}
    elif event == "idle_terminate":
        title = _("Idle")
        msg = _("Session will be terminated.")
    elif event == "forbidden":
        title = _("Forbidden time")
        msg = _("Session will end in %(grace)d sec.") % {"grace": kw["grace"]}
    elif event == "interval_warn":
        title = _("Time is up")
        msg = _("Allowed interval ends in %(remain)d min.") % {"remain": kw["remain"]}
    elif event == "quota_warn":
        title = _("Time left")
        msg = _("%(remain)d min until daily limit.") % {"remain": kw["remain"]}
    elif event == "periodic":
        title = _("Time left")
        msg = _("%(remain)d min.") % {"remain": kw["remain"]}
    else:
        log(f"notify_user: unknown event {event!r}")
        return False

    return send_notify(username, title, msg)

def _do_terminate(store, username):
    try:
        log(f"TERMINATING {username}")
        notify_user(username, "time_is_up_terminate")
        time.sleep(1)
        try:
            r = subprocess.run(["pkill", "-TERM", "-u", username], timeout=10)
            if r.returncode not in (0, 1):
                log(f"_do_terminate: TERM {username} rc={r.returncode}")
        except Exception as e:
            log(f"_do_terminate: TERM {username}: {e!r}")
        time.sleep(2)
        try:
            r = subprocess.run(["pkill", "-KILL", "-u", username], timeout=10)
            if r.returncode not in (0, 1):
                log(f"_do_terminate: KILL {username} rc={r.returncode}")
        except Exception as e:
            log(f"_do_terminate: KILL {username}: {e!r}")
    finally:
        store.update(username, terminating=False)

def request_terminate(store, username):
    if not store.claim_terminate(username):
        return False
    threading.Thread(target=_do_terminate, args=(store, username), daemon=True).start()
    return True

# --- Main loop ---
def main_loop(store):
    warned_quota = set()
    warned_interval = {}
    warned_idle = set()
    prev_logged = set()

    while True:
        now = datetime.datetime.now()
        today = now.date().isoformat()

        if store.reset_day(today):
            warned_quota.clear()
            warned_interval.clear()
            warned_idle.clear()

        logged = get_logged_in_users()

        new_logins = logged - prev_logged
        if new_logins:
            log(f"new login(s): {sorted(new_logins)}; "
                f"logged={sorted(logged)} prev={sorted(prev_logged)}")
        for user in new_logins:
            warned_quota.discard(user)
            warned_interval.pop(user, None)
            warned_idle.discard(user)
            store.update(user,
                         last_usage_tick=time.time(),
                         forbidden_since=0)
        warned_quota &= logged
        warned_idle &= logged
        prev_logged = logged

        rules = load_conf()

        for user in logged:
            if _is_parent(user):
                continue

            us = store.get_user(user)
            if us.get("terminating"):
                continue

            rule, interval, next_start, found = find_rule(rules, user, now)
            if not found:
                if us.get("forbidden_since"):
                    store.update(user, forbidden_since=0)
                continue

            r = rule
            usage = us["usage"]
            extra = us["extra"]
            warn = r["warn"]
            quota = (r["maxday"] + extra) if r["maxday"] > 0 else None

            if time.time() - us["last_usage_tick"] >= USAGE_TICK:
                usage += 1
                store.update(user,
                             usage=usage,
                             last_usage_tick=time.time())

            # --- idle ---
            if r["maxidle"] > 0:
                idle = get_idle_minutes(user)
                if idle is not None and idle >= r["maxidle"]:
                    if user not in warned_idle:
                        notify_user(user, "idle_warn", warn=warn)
                        warned_idle.add(user)
                    if idle >= r["maxidle"] + warn:
                        request_terminate(store, user)
                        warned_idle.discard(user)
                        continue
                else:
                    warned_idle.discard(user)

            # --- forbidden time ---
            if interval is None:
                us2 = store.get_user(user)
                fs = us2.get("forbidden_since") or 0
                if not fs:
                    store.update(user, forbidden_since=time.time())
                    notify_user(user, "forbidden", grace=FORBIDDEN_GRACE)
                elif time.time() - fs >= FORBIDDEN_GRACE:
                    request_terminate(store, user)
                    store.update(user, forbidden_since=0)
                    warned_quota.discard(user)
                continue
            if us.get("forbidden_since"):
                store.update(user, forbidden_since=0)

            # --- daily quota ---
            if quota is not None and usage >= quota:
                request_terminate(store, user)
                warned_quota.discard(user)
                continue

            # --- interval end warning ---
            t = now.hour * 60 + now.minute
            interval_end = interval[1]
            if interval_end - t <= warn and interval_end >= t:
                if warned_interval.get(user) != interval_end:
                    remain = interval_end - t
                    notify_user(user, "interval_warn", remain=remain)
                    warned_interval[user] = interval_end

            # --- quota warning ---
            if quota is not None and quota - usage <= warn and usage < quota:
                if user not in warned_quota:
                    notify_user(user, "quota_warn", remain=quota - usage)
                    warned_quota.add(user)
            elif quota is not None and quota - usage > warn:
                warned_quota.discard(user)

            # --- periodic notify ---
            if r["notify"] > 0 and quota is not None:
                if time.time() - us["last_notify"] >= r["notify"] * 60:
                    notify_user(user, "periodic", remain=max(0, quota - usage))
                    store.update(user, last_notify=time.time())

        store.flush()
        time.sleep(TICK)

# --- Socket server ---
def peer_uid(conn):
    creds = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED,
                            struct.calcsize("3i"))
    pid, uid, gid = struct.unpack("3i", creds)
    return uid

def is_authorized(uid):
    if uid == 0:
        return True
    parents_gid = _get_parents_gid()
    if parents_gid is None:
        return False
    try:
        user = pwd.getpwuid(uid)
    except KeyError:
        return False
    return parents_gid in os.getgrouplist(user.pw_name, user.pw_gid)

def _recv_exact(conn, n):
    buf = b""
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf

def _recv_msg(conn):
    hdr = _recv_exact(conn, 4)
    if hdr is None:
        return None
    (length,) = struct.unpack(">I", hdr)
    if length == 0 or length > 16 * 1024 * 1024:
        raise ValueError(f"bad message length: {length}")
    payload = _recv_exact(conn, length)
    if payload is None:
        return None
    return json.loads(payload.decode())

def _send_msg(conn, obj):
    payload = json.dumps(obj).encode()
    conn.sendall(struct.pack(">I", len(payload)) + payload)

def socket_server(store):
    try:
        os.unlink(SOCK)
    except FileNotFoundError:
        pass
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(SOCK)
    os.chmod(SOCK, 0o660)
    parents_gid = _get_parents_gid()
    if parents_gid is not None:
        try:
            os.chown(SOCK, 0, parents_gid)
        except Exception as e:
            log(f"socket_server: chown failed: {e!r}")
    srv.listen(5)

    while True:
        conn, _ = srv.accept()
        try:
            uid = peer_uid(conn)
            if not is_authorized(uid):
                log(f"socket_server: permission denied for uid={uid}")
                try:
                    _send_msg(conn, {"ok": False, "code": "permission_denied",
                                     "error": "permission denied"})
                except Exception:
                    pass
                continue

            req = _recv_msg(conn)
            if req is None:
                continue
            cmd = req.get("cmd")
            resp = {"ok": False, "code": "unknown", "error": "unknown error"}

            if cmd == "list":
                snap = store.snapshot()
                rules = load_conf()
                wildcard_present = any("*" in r["users"] for r in rules)
                users = []
                seen = set()
                for r in rules:
                    for u in r["users"]:
                        if u == "*" or u in seen:
                            continue
                        seen.add(u)
                        us = snap["users"].get(u, {})
                        users.append({
                            "user": u,
                            "usage": us.get("usage", 0),
                            "extra": us.get("extra", 0),
                            "maxday": r["maxday"],
                            "warn": r["warn"],
                            "notify": r["notify"],
                            "maxidle": r["maxidle"],
                        })
                resp = {"ok": True, "users": users,
                        "wildcard_present": wildcard_present}

            elif cmd == "add_extra":
                user = req.get("user")
                mins = req.get("minutes")
                if not user:
                    resp = {"ok": False, "code": "user_required",
                            "error": "user required"}
                else:
                    try:
                        mins = int(mins)
                    except (TypeError, ValueError):
                        resp = {"ok": False, "code": "bad_minutes",
                                "error": "minutes must be an integer"}
                        mins = None
                    if mins is not None:
                        new_extra = store.add_extra(user, mins)
                        store.flush(force=True)
                        resp = {"ok": True, "extra": new_extra}

            elif cmd == "users":
                try:
                    resp = {"ok": True, "users": list_system_users()}
                except Exception as e:
                    resp = {"ok": False, "code": "internal",
                            "error": str(e)}

            elif cmd == "get_rules":
                user = req.get("user")
                if not user:
                    resp = {"ok": False, "code": "user_required",
                            "error": "user required"}
                else:
                    resp = {"ok": True, "rules": get_rules_from_conf(user)}

            elif cmd == "set_rules":
                user = req.get("user")
                rules = req.get("rules")
                if not user:
                    resp = {"ok": False, "code": "user_required",
                            "error": "user required"}
                elif not isinstance(rules, list):
                    resp = {"ok": False, "code": "bad_rules",
                            "error": "rules must be a list"}
                else:
                    times_list, err = set_rules_in_conf(user, rules)
                    if err:
                        resp = {"ok": False, "code": "bad_rules",
                                "error": err}
                    else:
                        resp = {"ok": True, "times": times_list}

            elif cmd == "delete_rules":
                user = req.get("user")
                if not user:
                    resp = {"ok": False, "code": "user_required",
                            "error": "user required"}
                else:
                    removed = delete_rules_in_conf(user)
                    resp = {"ok": True, "removed": removed}

            elif cmd == "get_wildcard_rules":
                resp = {"ok": True, "rules": get_wildcard_rules_from_conf()}

            elif cmd == "set_wildcard_rules":
                rules = req.get("rules")
                if not isinstance(rules, list):
                    resp = {"ok": False, "code": "bad_rules",
                            "error": "rules must be a list"}
                else:
                    times_list, err = set_wildcard_rules_in_conf(rules)
                    if err:
                        resp = {"ok": False, "code": "bad_rules",
                                "error": err}
                    else:
                        resp = {"ok": True, "times": times_list}

            elif cmd == "set_notify":
                resp = {"ok": False, "code": "config_field",
                        "error": "NOTIFY is a config field; edit tkpr.conf"}

            else:
                resp = {"ok": False, "code": "unknown_command",
                        "error": f"unknown command: {cmd!r}"}

            _send_msg(conn, resp)
        except Exception as e:
            try:
                _send_msg(conn, {"ok": False, "code": "internal",
                                 "error": str(e)})
            except Exception:
                pass
        finally:
            conn.close()

# --- Entry point ---
if __name__ == "__main__":
    os.makedirs("/var/lib/tkpr", exist_ok=True)
    log("tkprd started")

    store = StateStore(STATE_FILE).load()

    def on_sigterm(signum, frame):
        try:
            store.flush(force=True)
        except Exception:
            pass
        sys.exit(0)

    signal.signal(signal.SIGTERM, on_sigterm)
    signal.signal(signal.SIGINT, on_sigterm)

    threading.Thread(target=socket_server, args=(store,), daemon=True).start()

    try:
        main_loop(store)
    finally:
        try:
            store.flush(force=True)
        except Exception:
            pass
