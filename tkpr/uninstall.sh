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
[ "$(id -u)" -eq 0 ] || { echo "Запустите от root"; exit 1; }

echo "=== Удаление tkpr ==="
/etc/init.d/tkprd stop 2>/dev/null || true
update-rc.d -f tkprd remove 2>/dev/null || true

rm -f /etc/init.d/tkprd
rm -f /usr/local/bin/tkprd /usr/local/bin/tkprctl /usr/local/bin/tkpr-notify /usr/local/bin/tkpr-gui
rm -f /etc/xdg/autostart/tkpr-notify.desktop
rm -f /run/tkpr.sock /run/tkprd.pid
rm -rf /etc/tkpr /var/lib/tkpr
rm -f /var/log/tkprd.log

echo "Группа parents не удалена (может использоваться другими приложениями)."
echo "=== Удаление завершено ==="
