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

echo "=== Установка tkpr ==="
apt-get update
apt-get install -y python3 python3-pyqt5 python3-utmp xprintidle pkexec libnotify-bin

# Создать группу parents, если нет
getent group parents >/dev/null || groupadd parents
echo "Добавьте родителя в группу parents: usermod -aG parents <username>"

# Каталоги
mkdir -p /etc/tkpr /var/lib/tkpr /var/log
touch /var/log/tkprd.log

# Конфиг
if [ ! -f /etc/tkpr/tkpr.conf ]; then
    cp tkpr.conf.sample /etc/tkpr/tkpr.conf
    chmod 644 /etc/tkpr/tkpr.conf
fi

# Бинарники
cp tkprd /usr/local/bin/
cp tkprctl /usr/local/bin/
cp tkpr-notify /usr/local/bin/
cp tkpr-gui /usr/local/bin/
chmod 755 /usr/local/bin/tkprd /usr/local/bin/tkprctl /usr/local/bin/tkpr-notify /usr/local/bin/tkpr-gui

# Init-скрипт sysvinit
cat > /etc/init.d/tkprd <<'EOF'
#!/bin/sh
### BEGIN INIT INFO
# Provides:          tkprd
# Required-Start:    $remote_fs $syslog
# Required-Stop:     $remote_fs $syslog
# Default-Start:     2 3 4 5
# Default-Stop:      0 1 6
# Short-Description: Tkpr parental control daemon
### END INIT INFO
DAEMON=/usr/local/bin/tkprd
PIDFILE=/run/tkprd.pid

case "$1" in
  start)
    echo "Starting tkprd..."
    start-stop-daemon --start --background --make-pidfile --pidfile $PIDFILE --exec $DAEMON
    ;;
  stop)
    echo "Stopping tkprd..."
    start-stop-daemon --stop --pidfile $PIDFILE --retry TERM/10/KILL/5
    rm -f $PIDFILE
    ;;
  restart)
    $0 stop; $0 start
    ;;
  *)
    echo "Usage: $0 {start|stop|restart}"
    exit 1
    ;;
esac
exit 0
EOF
chmod 755 /etc/init.d/tkprd
update-rc.d tkprd defaults

# Автозапуск агента (опционально)
cat > /etc/xdg/autostart/tkpr-notify.desktop <<'EOF'
[Desktop Entry]
Type=Application
Name=Tkpr Notify
Exec=/usr/local/bin/tkpr-notify
Terminal=false
Hidden=false
EOF

# Запуск демона
/etc/init.d/tkprd start

echo "=== Установка завершена ==="
echo "1. Добавьте родителя в группу parents: usermod -aG parents <username>"
echo "2. Отредактируйте /etc/tkpr/tkpr.conf"
echo "3. Перезайдите в сеанс или выполните: newgrp parents"
echo "4. Запустите GUI: tkpr-gui (или pkexec tkprctl list для проверки)"
