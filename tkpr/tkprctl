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

import sys, json, socket

SOCK = "/run/tkpr.sock"

def send(req):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.connect(SOCK)
    s.send(json.dumps(req).encode())
    data = s.recv(65536).decode()
    s.close()
    return json.loads(data)

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: tkprctl list | add-extra USER MIN | set-notify USER VAL")
        sys.exit(1)
    cmd = sys.argv[1]
    if cmd == "list":
        print(json.dumps(send({"cmd": "list"}), indent=2, ensure_ascii=False))
    elif cmd == "add-extra":
        print(send({"cmd": "add_extra", "user": sys.argv[2], "minutes": int(sys.argv[3])}))
    elif cmd == "set-notify":
        print(send({"cmd": "set_notify", "user": sys.argv[2], "value": int(sys.argv[3])}))
