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

import sys, json, socket, struct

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

def usage():
    print("Usage:")
    print("  tkprctl list [--json]")
    print("  tkprctl add-extra USER MINUTES [--json]")
    print("")
    print("Options:")
    print("  --json   print raw JSON instead of human-readable text")
    print("")
    print("Note: NOTIFY is a config field. Edit /etc/tkpr/tkpr.conf")
    print("      to change the periodic notification interval.")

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
            print(f"Error: {resp.get('error', 'unknown')}", file=sys.stderr)
            return 1
        users = resp.get("users", [])
        if not users:
            print("No users configured.")
            return 0
        for u in users:
            quota = u["maxday"] + u["extra"] if u["maxday"] > 0 else None
            if quota is not None:
                remain = max(0, quota - u["usage"])
                print(f"{u['user']}: used {u['usage']} min, "
                      f"extra {u['extra']} min, "
                      f"remaining {remain} min "
                      f"(limit {u['maxday']} min, "
                      f"warn {u['warn']} min, "
                      f"notify {u['notify']} min, "
                      f"idle {u['maxidle']} min)")
            else:
                print(f"{u['user']}: used {u['usage']} min, "
                      f"extra {u['extra']} min, no daily limit "
                      f"(warn {u['warn']} min, "
                      f"notify {u['notify']} min, "
                      f"idle {u['maxidle']} min)")
        return 0

    elif cmd == "add-extra":
        if len(args) != 3:
            print("Usage: tkprctl add-extra USER MINUTES", file=sys.stderr)
            return 1
        user = args[1]
        try:
            mins = int(args[2])
        except ValueError:
            print("MINUTES must be an integer", file=sys.stderr)
            return 1
        resp = send({"cmd": "add_extra", "user": user, "minutes": mins})
        if json_mode:
            print(json.dumps(resp, indent=2, ensure_ascii=False))
            return 0 if resp.get("ok") else 1
        if not resp.get("ok"):
            print(f"Error: {resp.get('error', 'unknown')}", file=sys.stderr)
            return 1
        print(f"OK: {user} now has {resp['extra']} bonus minutes today.")
        return 0

    else:
        print(f"Unknown command: {cmd}", file=sys.stderr)
        usage()
        return 1

if __name__ == "__main__":
    sys.exit(main())
