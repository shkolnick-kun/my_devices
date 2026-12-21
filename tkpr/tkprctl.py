#!/usr/bin/env python3
# /usr/local/bin/tkprctl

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

import sys, os, json, socket, struct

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
            "tkprctl: cannot find the 'i18n' package. "
            "Install it to /usr/local/lib/tkpr/i18n or run from the repository.\n"
        )
        sys.exit(1)

_setup_path()
import i18n as _i18n

_trans = _i18n.setup()
_ = _trans.gettext
ngettext = _trans.ngettext

SOCK = "/run/tkpr.sock"

def _recv_exact(s, n):
    buf = b""
    while len(buf) < n:
        chunk = s.recv(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf

def send(req):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.connect(SOCK)
    try:
        payload = json.dumps(req).encode()
        s.sendall(struct.pack(">I", len(payload)) + payload)
        hdr = _recv_exact(s, 4)
        if hdr is None:
            raise RuntimeError("connection closed by daemon")
        (length,) = struct.unpack(">I", hdr)
        data = _recv_exact(s, length)
        if data is None:
            raise RuntimeError("connection closed by daemon")
    finally:
        s.close()
    return json.loads(data.decode())

def _err_text(resp):
    code = resp.get("code")
    if code == "permission_denied":
        return _("Permission denied")
    if code == "user_required":
        return _("User is required")
    if code == "bad_minutes":
        return _("MINUTES must be an integer")
    if code == "bad_rules":
        return _("Invalid rules")
    if code == "unknown_command":
        return _("Unknown command")
    return resp.get("error", _("unknown error"))

def usage():
    print(_("Usage:"))
    print("  tkprctl list [--json]")
    print("  tkprctl add-extra USER MINUTES [--json]")
    print("")
    print(_("Options:"))
    print(_("  --json   print raw JSON instead of human-readable text"))
    print("")
    print(_("Note: NOTIFY is a config field. Edit /etc/tkpr/tkpr.conf"))
    print(_("      to change the periodic notification interval."))

def main():
    args = sys.argv[1:]
    json_mode = False
    if "--json" in args:
        json_mode = True
        args.remove("--json")

    if not args:
        usage()
        return 1

    cmd = args[0]

    if cmd == "list":
        resp = send({"cmd": "list"})
        if json_mode:
            print(json.dumps(resp, indent=2, ensure_ascii=False))
            return 0 if resp.get("ok") else 1
        if not resp.get("ok"):
            print(_("Error: %(err)s") % {"err": _err_text(resp)},
                  file=sys.stderr)
            return 1
        users = resp.get("users", [])
        if not users:
            print(_("No users configured."))
            return 0
        for u in users:
            quota = u["maxday"] + u["extra"] if u["maxday"] > 0 else None
            if quota is not None:
                remain = max(0, quota - u["usage"])
                print(_("%(user)s: used %(usage)d min, "
                        "extra %(extra)d min, "
                        "remaining %(remain)d min "
                        "(limit %(maxday)d min, "
                        "warn %(warn)d min, "
                        "notify %(notify)d min, "
                        "idle %(maxidle)d min)") % {
                    "user": u["user"],
                    "usage": u["usage"],
                    "extra": u["extra"],
                    "remain": remain,
                    "maxday": u["maxday"],
                    "warn": u["warn"],
                    "notify": u["notify"],
                    "maxidle": u["maxidle"],
                })
            else:
                print(_("%(user)s: used %(usage)d min, "
                        "extra %(extra)d min, no daily limit "
                        "(warn %(warn)d min, "
                        "notify %(notify)d min, "
                        "idle %(maxidle)d min)") % {
                    "user": u["user"],
                    "usage": u["usage"],
                    "extra": u["extra"],
                    "warn": u["warn"],
                    "notify": u["notify"],
                    "maxidle": u["maxidle"],
                })
        return 0

    elif cmd == "add-extra":
        if len(args) != 3:
            print(_("Usage: tkprctl add-extra USER MINUTES"), file=sys.stderr)
            return 1
        user = args[1]
        try:
            mins = int(args[2])
        except ValueError:
            print(_("MINUTES must be an integer"), file=sys.stderr)
            return 1
        resp = send({"cmd": "add_extra", "user": user, "minutes": mins})
        if json_mode:
            print(json.dumps(resp, indent=2, ensure_ascii=False))
            return 0 if resp.get("ok") else 1
        if not resp.get("ok"):
            print(_("Error: %(err)s") % {"err": _err_text(resp)},
                  file=sys.stderr)
            return 1
        print(_("OK: %(user)s now has %(extra)d bonus minutes today.") % {
            "user": user, "extra": resp["extra"]})
        return 0

    else:
        print(_("Unknown command: %(cmd)s") % {"cmd": cmd}, file=sys.stderr)
        usage()
        return 1

if __name__ == "__main__":
    sys.exit(main())
