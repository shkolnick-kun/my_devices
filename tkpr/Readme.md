# tkpr - Parental Control for Devuan (no systemd)

A lightweight analog of timekpr-nExT for systems without systemd.
Built for Devuan with sysvinit, X11, LightDM/Slim, and Cinnamon.

License: GNU Affero General Public License v3.0 (AGPL-3.0)
See the LICENSE file for the full text.

---

## 1. Overview

tkpr limits computer usage for selected users ("children") by:

- Weekly schedule with multiple time intervals per day.
- Daily time limit (minutes).
- Idle timeout (auto-logout after N minutes of inactivity).
- Periodic notifications with remaining time.
- Soft logout warning (desktop notification) before the session
  is terminated, so files can be saved.

The system has three components:

| Component     | Runs as         | Purpose                                      |
|---------------|-----------------|----------------------------------------------|
| tkprd         | root (sysvinit) | Time tracking, schedule checks, termination  |
| tkpr-notify   | child session   | PyQt agent (optional, currently a stub)      |
| tkpr-gui      | parent          | PyQt GUI: users, rules editor, bonus time    |

Communication between GUI/CLI and the daemon uses a Unix socket
(/run/tkpr.sock, mode 0660, group "parents"). Access is enforced
by the daemon via SO_PEERCRED: only root and members of the
"parents" group may connect.

The configuration file /etc/tkpr/tkpr.conf is owned by
root:parents with mode 0660. The parent GUI reads and writes it
directly. The daemon only reads it. tkprctl never writes it.

---

## 2. Requirements

- Devuan (or any Debian-based system with sysvinit/OpenRC).
- Python 3.7+.
- Packages (installed by install.sh):
  - python3
  - python3-pyqt5
  - python3-utmp
  - xprintidle
  - libnotify-bin

systemd, logind, elogind are not required. pkexec is not required.

---

## 3. Installation

Run as root:

    sudo ./install.sh

The script will:

1. Install dependencies via apt-get.
2. Create the "parents" group if missing.
3. Install binaries to /usr/local/bin/.
4. Create /etc/tkpr/tkpr.conf from the sample (if missing) and
   set ownership root:parents, mode 0660.
5. Install and enable the sysvinit service /etc/init.d/tkprd.
6. Install /etc/xdg/autostart/tkpr-notify.desktop for all users.
7. Install /usr/share/applications/tkpr-gui.desktop for the menu.
8. Start the daemon.

After installation:

1. Add the parent user to the "parents" group:

       sudo usermod -aG parents <parent_user>

2. Log out and log back in (or run `newgrp parents`).
3. Edit /etc/tkpr/tkpr.conf (see section 5), or use the GUI.
4. Restart the daemon:

       sudo /etc/init.d/tkprd restart

5. Test:

       tkprctl list

6. Launch the GUI:

       tkpr-gui

---

## 4. Uninstallation

Run as root:

    sudo ./uninstall.sh

This stops the daemon, removes init scripts, binaries, autostart
and menu entries, configuration, state, and logs. The "parents"
group is NOT removed.

---

## 5. Configuration File

Path: /etc/tkpr/tkpr.conf
Owner: root:parents, mode 0660.
Format: one rule per line, first match wins.

    TIMES:USERS:MAXIDLE:MAXDAY:WARN:NOTIFY

Fields:

| Field   | Description                                                       |
|---------|-------------------------------------------------------------------|
| TIMES   | Days and optional intervals. Time is HHMM (no colon).             |
|         | Al = all days, Wk = weekdays (Mon-Fri).                           |
|         | Days can also be listed: Mo,Tu,We,Th,Fr,Sa,Su                     |
|         | Examples:                                                         |
|         |   Al                                                              |
|         |   Wk 0800-0930,1400-1600                                          |
|         |   Sa,Su 1000-1200                                                 |
| USERS   | Comma-separated usernames. "*" = all users.                       |
| MAXIDLE | Idle timeout in minutes before logout. 0 = disabled.              |
| MAXDAY  | Daily limit in minutes. 0 = no limit.                             |
| WARN    | Minutes before termination to show a warning. Minimum 1.          |
| NOTIFY  | Periodic notification interval in minutes. 0 = disabled.          |

Lines starting with "#" and empty lines are ignored.

Example:

    # TIMES:USERS:MAXIDLE:MAXDAY:WARN:NOTIFY
    Wk 0800-0930,1400-1600:child:30:120:5:15
    Sa,Su 1000-1200,1500-1800:child:45:180:5:30

The daemon reads the file every 10 seconds. Changes take effect
without a restart (but a restart applies them immediately).

Bonus minutes are stored in /var/lib/tkpr/state.json and are
managed via tkprctl add-extra or the parent GUI. They are NOT
part of the configuration file.

---

## 6. Usage

### 6.1 Parent GUI

Run:

    tkpr-gui

The GUI has two tabs:

- **Users**: lists each child user with minutes used today,
  remaining minutes, and buttons "+30 min" / "-10 min" to adjust
  bonus time for the current day. A "Refresh" button reloads the
  list. The list auto-refreshes every 30 seconds.
- **Rules**: a table editor for /etc/tkpr/tkpr.conf. Columns are
  TIMES, USERS, MAXIDLE, MAXDAY, WARN, NOTIFY. Buttons: "Add rule",
  "Delete rule", "Reload", "Save". "Save" validates each row and
  writes the file atomically. The daemon picks up the change within
  10 seconds.

The GUI runs as the parent user (member of "parents"). It does not
require root and does not ask for a password. Access to the socket
and to the config file is granted by group membership.

### 6.2 CLI

The tkprctl utility talks to the daemon over the Unix socket.

List users and status (human-readable):

    tkprctl list

List users and status (JSON, for scripts):

    tkprctl --json list

Add bonus minutes for today:

    tkprctl add-extra <username> <minutes>

Negative minutes are allowed; the result is clamped to 0:

    tkprctl add-extra child -10

The `--json` flag may appear anywhere in the command line.

tkprctl does not write the configuration file. To edit rules,
use the GUI or `sudo nano /etc/tkpr/tkpr.conf`.

All tkprctl commands require the caller to be root or a member of
the "parents" group. The daemon enforces this via SO_PEERCRED and
returns "permission denied" otherwise.

---

## 7. How It Works

### 7.1 Time tracking

The daemon reads /var/run/utmp every 10 seconds (via python3-utmp,
with a fallback to the `who` command). For each configured child
user with an active USER_PROCESS entry, the usage counter is
incremented once per minute (USAGE_TICK = 60 seconds).

Daily counters are reset at midnight. Bonus minutes (extra) are
also reset at midnight.

### 7.2 Schedule matching

TIMES is a whitelist: only the listed days and intervals are
allowed. If a day is not listed, the whole day is forbidden. If
intervals are omitted, the whole day (00:00-23:59) is allowed,
subject only to MAXDAY.

Time is HHMM without a colon (e.g. 0800, 1335), so the colon
remains a pure field separator in the config file.

If the current time is outside any allowed interval, the daemon
starts a FORBIDDEN_GRACE timer (60 seconds) and terminates the
session when it expires. This matches the requirement: the user
can log in, but cannot use the computer for long.

### 7.3 Quota, warnings, and termination

On each tick (every 10 seconds) the daemon computes:

- quota = MAXDAY + extra (if MAXDAY > 0)
- interval_end = end of the current allowed interval

Warnings are sent when:

- quota - usage <= WARN (daily limit approaching)
- interval_end - now <= WARN (interval ending)

Termination happens when:

- usage >= quota (daily limit exhausted) - immediate
- now is outside any allowed interval (after FORBIDDEN_GRACE)
- idle time >= MAXIDLE + WARN (after an idle warning)

Termination uses pkill -TERM -u <user>, then pkill -KILL -u <user>
after 2 seconds.

### 7.4 Notifications

Notifications are sent from the daemon via notify-send, executed
as the child user with DISPLAY, XAUTHORITY and
DBUS_SESSION_BUS_ADDRESS taken from the child's graphical session
(found by scanning /proc/<pid>/environ). No agent is required in
the child session for notifications.

The tkpr-notify agent is installed and started at login, but is
currently a stub: it does not receive commands from the daemon.
Periodic notifications and the final warning are delivered by the
daemon itself.

### 7.5 Idle detection

The daemon finds the child's graphical session process, reads
DISPLAY and XAUTHORITY from /proc/<pid>/environ, and calls
xprintidle as the child user via runuser. If idle time >= MAXIDLE,
an idle warning is sent. If idle time >= MAXIDLE + WARN minutes,
the session is terminated.

If xprintidle is unavailable, idle detection is skipped for that
user.

### 7.6 State file

State is stored in /var/lib/tkpr/state.json:

    {
      "date": "YYYY-MM-DD",
      "users": {
        "<name>": {
          "usage": 42,
          "extra": 30,
          "last_notify": 1734081000.0,
          "last_usage_tick": 1734081060.0,
          "forbidden_since": 0
        }
      }
    }

The file is written atomically (tmp + os.replace) only when
something changes: once per minute during usage increments, on
add_extra, on date rollover, and on shutdown. It is not written
on every tick.

---

## 8. Security Model

Threat model: the child is a regular user with no root and no sudo
privileges.

- The daemon runs as root, so the child cannot send it SIGKILL or
  SIGTERM.
- The Unix socket is mode 0660, group "parents". The daemon checks
  SO_PEERCRED on every connection and rejects anyone who is not
  root and not a member of "parents".
- The config file is root:parents 0660. The child cannot read or
  write it. The parent GUI reads and writes it directly.
- The child can kill tkpr-notify, but the daemon still enforces
  limits and terminates the session. The agent is a convenience,
  not a control mechanism.

If the child has root or sudo ALL, no software protection is
possible. Do not give the child root access.

---

## 9. File Locations

| Path                                   | Purpose                          |
|----------------------------------------|----------------------------------|
| /usr/local/bin/tkprd                   | Daemon                           |
| /usr/local/bin/tkprctl                 | CLI utility                      |
| /usr/local/bin/tkpr-notify             | Session agent (stub)             |
| /usr/local/bin/tkpr-gui                | Parent GUI                       |
| /etc/tkpr/tkpr.conf                    | Configuration (root:parents 0660)|
| /etc/init.d/tkprd                      | sysvinit service                 |
| /etc/xdg/autostart/tkpr-notify.desktop | Autostart entry for all users    |
| /usr/share/applications/tkpr-gui.desktop | Menu entry for the parent GUI  |
| /run/tkpr.sock                         | Unix socket (daemon <-> GUI/CLI) |
| /run/tkprd.pid                         | PID file                         |
| /var/lib/tkpr/state.json               | Daily usage and bonus minutes    |
| /var/log/tkprd.log                     | Daemon log                       |

---

## 10. Known Limitations

- The PyQt warning dialog in tkpr-notify is a stub. The daemon
  currently uses notify-send + pkill. A full dialog with countdown
  and a "Save and exit" button is planned.
- Idle detection requires X11 and xprintidle. Wayland is not
  supported.
- utmp may not be updated in some autologin configurations. The
  daemon additionally checks for Xorg/Xwayland processes via psutil
  as a fallback (planned).
- MAXSESS (per-session limit) is not implemented. Only daily limits
  and schedules are supported.
- When an interval ends, the session is terminated after
  FORBIDDEN_GRACE (60 seconds), not immediately. This gives the
  user a short grace period, but is asymmetric with quota
  exhaustion, which terminates immediately.

---

## 11. Development

Project layout:

    tkpr/
    |- tkprd              # daemon
    |- tkprctl            # CLI
    |- tkpr-notify        # session agent (stub)
    |- tkpr-gui           # parent GUI
    |- tkpr.conf.sample   # sample config
    |- install.sh         # installer
    |- uninstall.sh       # uninstaller
    |- README.md          # this file
    |- LICENSE            # AGPL-3.0 text

All components are written in Python 3 and use PyQt5 for the GUI.

---

## 12. License

Copyright (C) 2024  tkpr contributors

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU Affero General Public License as
published by the Free Software Foundation, either version 3 of the
License, or (at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU Affero General Public License for more details.

You should have received a copy of the GNU Affero General Public
License along with this program.  If not, see
<https://www.gnu.org/licenses/>.

The full license text is in the LICENSE file.
