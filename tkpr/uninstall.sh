#!/bin/bash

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

set -e
[ "$(id -u)" -eq 0 ] || { echo "Run as root"; exit 1; }

echo "=== Uninstalling tkpr ==="
/etc/init.d/tkprd stop 2>/dev/null || true
update-rc.d -f tkprd remove 2>/dev/null || true

rm -f /etc/init.d/tkprd
rm -f /usr/local/bin/tkprd.py /usr/local/bin/tkprctl.py \
      /usr/local/bin/tkpr-notify.py /usr/local/bin/tkpr-gui.py
rm -rf /usr/local/lib/tkpr/i18n
rmdir /usr/local/lib/tkpr 2>/dev/null || true
rm -rf /usr/share/locale/*/LC_MESSAGES/tkpr.mo
rm -f /etc/xdg/autostart/tkpr-notify.desktop
rm -f /usr/share/applications/tkpr-gui.desktop
rm -f /run/tkpr.sock /run/tkprd.pid
rm -rf /etc/tkpr /var/lib/tkpr
rm -f /var/log/tkprd.log

echo "The 'parents' group was not removed (it may be used by other applications)."
echo "=== Uninstall complete ==="
