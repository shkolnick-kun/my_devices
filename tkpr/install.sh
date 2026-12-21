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

echo "=== Installing tkpr ==="
apt-get update
apt-get install -y python3 python3-pyqt5 python3-utmp xprintidle libnotify-bin gettext

# Create parents group if missing
if ! getent group parents >/dev/null; then
    groupadd parents
    echo "Created group 'parents'."
fi

# Directories
mkdir -p /etc/tkpr /var/lib/tkpr /var/log /usr/local/lib/tkpr/i18n
touch /var/log/tkprd.log

chown root:parents /etc/tkpr
chmod 770 /etc/tkpr

# Config
if [ ! -f /etc/tkpr/tkpr.conf ]; then
    cp tkpr.conf.sample /etc/tkpr/tkpr.conf
    echo "Installed default config to /etc/tkpr/tkpr.conf"
else
    echo "Keeping existing /etc/tkpr/tkpr.conf"
fi

chown root:parents /etc/tkpr/tkpr.conf
chmod 660 /etc/tkpr/tkpr.conf

# i18n package
cp i18n/__init__.py /usr/local/lib/tkpr/i18n/__init__.py
chmod 644 /usr/local/lib/tkpr/i18n/__init__.py

# Binaries
cp tkprd.py /usr/local/bin/tkprd.py
cp tkprctl.py /usr/local/bin/tkprctl.py
cp tkpr-notify.py /usr/local/bin/tkpr-notify.py
cp tkpr-gui.py /usr/local/bin/tkpr-gui.py
chmod 755 /usr/local/bin/tkprd.py /usr/local/bin/tkprctl.py \
          /usr/local/bin/tkpr-notify.py /usr/local/bin/tkpr-gui.py

# Translations
if command -v msgfmt >/dev/null 2>&1; then
    ./build-locale.sh mo
    if [ -d build/locale ]; then
        mkdir -p /usr/share/locale
        cp -r build/locale/* /usr/share/locale/
        echo "Installed translations to /usr/share/locale"
    fi
else
    echo "Warning: msgfmt not found; translations not installed." >&2
    echo "         Install gettext and re-run, or install .mo manually." >&2
fi

# Init script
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
DAEMON=/usr/local/bin/tkprd.py
PIDFILE=/run/tkprd.pid

case "$1" in
  start)
    if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
        echo "tkprd already running (pid $(cat "$PIDFILE"))"
        exit 0
    fi
    echo "Starting tkprd..."
    start-stop-daemon --start --background --make-pidfile --pidfile "$PIDFILE" \
        --exec "$DAEMON" --startas "$DAEMON"
    ;;
  stop)
    echo "Stopping tkprd..."
    start-stop-daemon --stop --pidfile "$PIDFILE" --retry TERM/10/KILL/5
    rm -f "$PIDFILE"
    ;;
  restart)
    "$0" stop
    "$0" start
    ;;
  status)
    if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
        echo "tkprd is running (pid $(cat "$PIDFILE"))"
        exit 0
    else
        echo "tkprd is not running"
        exit 1
    fi
    ;;
  *)
    echo "Usage: $0 {start|stop|restart|status}"
    exit 1
    ;;
esac
exit 0
EOF
chmod 755 /etc/init.d/tkprd
update-rc.d tkprd defaults

# Autostart for the notify agent (child session)
cat > /etc/xdg/autostart/tkpr-notify.desktop <<'EOF'
[Desktop Entry]
Type=Application
Name=Tkpr Notify
Exec=/usr/local/bin/tkpr-notify.py
Terminal=false
Hidden=false
EOF
chmod 644 /etc/xdg/autostart/tkpr-notify.desktop

# Desktop entry for the parent GUI (visible in the application menu)
cat > /usr/share/applications/tkpr-gui.desktop <<'EOF'
[Desktop Entry]
Type=Application
Name=Tkpr Parental Control
Exec=/usr/local/bin/tkpr-gui.py
Terminal=false
Categories=System;Settings;
EOF
chmod 644 /usr/share/applications/tkpr-gui.desktop

# Start the daemon
/etc/init.d/tkprd start

echo "=== Installation complete ==="
echo "Next steps:"
echo "  1. Add the parent user to the 'parents' group:"
echo "       usermod -aG parents <parent_user>"
echo "  2. Log out and log back in (or run: newgrp parents)"
echo "  3. Edit /etc/tkpr/tkpr.conf"
echo "  4. Restart the daemon: /etc/init.d/tkprd restart"
echo "  5. Test: tkprctl.py list"
echo "  6. Launch GUI: tkpr-gui.py"
