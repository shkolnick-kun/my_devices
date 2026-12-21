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
root:parents with mode 0660. The directory /etc/tkpr itself is
owned by root:parents with mode 0770, so the parent GUI can
create a temporary file and atomically replace tkpr.conf.
The daemon only reads the config. tkprctl never writes it.

State is stored in /var/lib/tkpr/state.json and is owned by root
(mode 0644). Only the daemon writes it; the GUI/CLI read it via
the socket (the "list" command returns a snapshot).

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
  - gettext (for building translations at install time)

systemd, logind, elogind are not required. pkexec is not required.

---

## 3. Installation

Run as root:

    sudo ./install.sh

The script will:

1. Install dependencies via apt-get (including gettext).
2. Create the "parents" group if missing.
3. Install the i18n package to /usr/local/lib/tkpr/i18n/.
4. Install binaries to /usr/local/bin/.
5. Create /etc/tkpr (root:parents 0770) and /etc/tkpr/tkpr.conf
   from the sample (if missing, root:parents 0660).
6. Build and install translations to /usr/share/locale/.
7. Install and enable the sysvinit service /etc/init.d/tkprd.
8. Install /etc/xdg/autostart/tkpr-notify.desktop for all users.
9. Install /usr/share/applications/tkpr-gui.desktop for the menu.
10. Start the daemon.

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

This stops the daemon, removes init scripts, binaries, the i18n
package, compiled translations, autostart and menu entries,
configuration, state, and logs. The "parents" group is NOT removed.

---

## 5. Configuration File

Path: /etc/tkpr/tkpr.conf
Owner: root:parents, mode 0660.
Format: one rule per line, first match wins (with explicit
rules taking precedence over the "*" wildcard; see below).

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

### 5.1 Rule matching semantics

The daemon looks up a rule for the user as follows:

1. All rules where the user is listed explicitly in USERS are
   considered, in file order.
2. Only if no explicit rule covers the current day, rules with
   "*" in USERS are considered, in file order.

For the first candidate rule whose TIMES field parses
successfully, the daemon decides whether the current moment is
allowed:

- If the current day is not listed in TIMES, the rule is found
  but currently forbidden (see section 7.3).
- If the day is allowed and the current time falls inside one of
  the intervals, the rule is active.
- If the day is allowed and the current time is outside all
  intervals, the rule is found but currently forbidden.

If no rule applies to the user at all (neither explicit nor "*"),
the user is not restricted: no quota, no idle timeout, no
termination.

---

## 6. Usage

### 6.1 Parent GUI

Run:

    tkpr-gui

The GUI has two tabs:

- **Users**: lists each child user with minutes used today,
  remaining minutes, and buttons "+15 min", "+30 min", "+60 min",
  "−10 min" to adjust bonus time for the current day. A "Refresh"
  button reloads the list. The list auto-refreshes every 30 seconds.
  Below the card there is a table of the user's personal rules with
  buttons "Edit rule…", "+ Add rule", "Delete rule".
- **Wildcard rules**: a table editor for the "*" rules in
  /etc/tkpr/tkpr.conf. Buttons: "Refresh", "Edit…", "+ Add",
  "Delete". Changes are written atomically by the daemon on request
  (`set_rules` / `set_wildcard_rules`).

The GUI runs as the parent user (member of "parents"). It does not
require root and does not ask for a password. Access to the socket
is granted by group membership.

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
returns "permission denied" (with `code: "permission_denied"`)
otherwise.

---

## 7. How It Works

### 7.1 Time tracking

The daemon reads /var/run/utmp every 10 seconds (via python3-utmp,
with a fallback to the `who` command). For each configured child
user with an active USER_PROCESS entry, the usage counter is
incremented once per minute (USAGE_TICK = 60 seconds).

Daily counters are reset at midnight. Bonus minutes (extra) are
also reset at midnight.

State is kept in memory in a single thread-safe StateStore
(threading.RLock) and flushed to /var/lib/tkpr/state.json
atomically (tmp + os.replace). Only the daemon writes the state
file. All socket commands ("list", "add-extra") operate on the
same in-memory state under the same lock, so there is no
read-modify-write race between the main loop and the socket
server.

### 7.2 Schedule matching

TIMES is a whitelist: only the listed days and intervals are
allowed. If a day is not listed, the whole day is forbidden. If
intervals are omitted, the whole day (00:00-23:59) is allowed,
subject only to MAXDAY.

Time is HHMM without a colon (e.g. 0800, 1335), so the colon
remains a pure field separator in the config file.

Rule lookup (see section 5.1):

- Explicit rules (user listed by name) are tried first, in file
  order.
- The "*" wildcard is only used if no explicit rule covers today.
- The first candidate rule that parses is used; the daemon does
  not fall through to later rules if the candidate is found but
  currently forbidden.

Consequences:

- If a rule for the user exists (explicit or "*") and the current
  day/time is outside the allowed intervals, the rule is found
  but forbidden. The daemon starts a FORBIDDEN_GRACE timer
  (20 seconds) and terminates the session when it expires. This
  means the user can log in, but cannot use the computer for long.
- If no rule applies to the user at all, the user is not
  restricted: no quota, no idle timeout, no termination. To
  forbid a user completely, add an explicit rule with a TIMES
  value that never matches (e.g. an empty interval list) or use
  MAXDAY=0 with an interval that covers nothing.

### 7.3 Quota, warnings, and termination

On each tick (every 10 seconds) the daemon computes:

- quota = MAXDAY + extra (if MAXDAY > 0)
- interval_end = end of the current allowed interval

Warnings are sent when:

- quota - usage <= WARN (daily limit approaching)
- interval_end - now <= WARN (interval ending)
- idle time >= MAXIDLE (idle warning)

Termination happens when:

- usage >= quota (daily limit exhausted) - immediate
- now is outside any allowed interval (rule found but forbidden)
  after FORBIDDEN_GRACE (20 seconds)
- idle time >= MAXIDLE + WARN (after an idle warning)

Termination is performed in a separate thread so the main loop
is not blocked by the pkill sleep sequence. The daemon sets a
"terminating" flag in the state (which also prevents duplicate
termination threads for the same user), sends a notification,
runs pkill -TERM -u <user>, waits 2 seconds, then runs
pkill -KILL -u <user>, and clears the flag. The flag is reset to
false on daemon startup, so a crash during termination does not
leave the user permanently in the "terminating" state.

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

The notification text is translated on the daemon side into the
child's language, taken from the child's session environment
(LC_ALL / LC_MESSAGES / LANG / LANGUAGE). If the child has no
locale or LANG=C, English is used. The daemon's own log messages
are always English.

When add-extra is used, last_notify is reset to 0 so the next
periodic "Time left" notification is sent on the next tick,
reflecting the new quota.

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
          "forbidden_since": 0,
          "terminating": false
        }
      }
    }

The file is written atomically (tmp + os.replace) only when
something changes: once per minute during usage increments, on
add_extra (immediately, forced), on date rollover, and on
shutdown. It is not written on every tick.

---

## 8. Security Model

Threat model: the child is a regular user with no root and no sudo
privileges.

- The daemon runs as root, so the child cannot send it SIGKILL or
  SIGTERM.
- The Unix socket is mode 0660, group "parents". The daemon checks
  SO_PEERCRED on every connection and rejects anyone who is not
  root and not a member of "parents".
- The config file is root:parents 0660. The directory /etc/tkpr is
  root:parents 0770, so members of "parents" can create a
  temporary file and atomically replace tkpr.conf, while the child
  (not in "parents") cannot read or write it. The daemon writes the
  config on request from an authorized client (set_rules /
  set_wildcard_rules).
- The child can kill tkpr-notify, but the daemon still enforces
  limits and terminates the session. The agent is a convenience,
  not a control mechanism.

If the child has root or sudo ALL, no software protection is
possible. Do not give the child root access.

---

## 9. File Locations

| Path                                   | Purpose                          |
|----------------------------------------|----------------------------------|
| /usr/local/bin/tkprd.py                | Daemon                           |
| /usr/local/bin/tkprctl.py              | CLI utility                      |
| /usr/local/bin/tkpr-notify.py          | Session agent (stub)             |
| /usr/local/bin/tkpr-gui.py             | Parent GUI                       |
| /usr/local/lib/tkpr/i18n/__init__.py   | i18n package (gettext wrapper)   |
| /usr/share/locale/<lang>/LC_MESSAGES/tkpr.mo | Compiled translations      |
| /etc/tkpr/                             | Config directory (root:parents 0770) |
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
  FORBIDDEN_GRACE (20 seconds), not immediately. This gives the
  user a short grace period, but is asymmetric with quota
  exhaustion, which terminates immediately.
- Bonus minutes added via add-extra are applied to the in-memory
  state immediately (and flushed to disk), but the main loop may
  not see the new extra until its next tick (up to 10 seconds).
  This is a deliberate trade-off; a strict guarantee would require
  re-reading the user record before every quota check.
- Rule matching stops at the first candidate rule that parses. If
  that rule is found but currently forbidden, later rules are not
  tried. This is intentional (first match wins) but differs from
  the "first active rule wins" semantics.
- Empty usernames in USERS (e.g. "child,") are ignored by rule
  lookup but may appear in "list" output as an empty entry.
- The socket protocol uses 4-byte big-endian length prefix + JSON.
  All clients (tkprctl, tkpr-gui) must speak the same protocol as
  the daemon; old clients will not work with a new daemon and vice
  versa.
- The pkill -u <user> termination kills all processes of the user,
  including dbus-daemon / Xorg session helpers. In Devuan without
  systemd this usually does not prevent the next login (tested with
  Cinnamon), but it is coarser than killing only the session
  processes.
- GUI standard Qt buttons (QMessageBox OK, etc.) may remain in the
  system language if Qt translations are not installed; tkpr's own
  buttons (Save, Cancel) are translated via gettext.

---

## 11. Internationalization (i18n)

All user-facing strings (daemon notifications, CLI output, GUI labels)
are translated using GNU gettext. The translation domain is `tkpr`,
and compiled `.mo` files are installed to
`/usr/share/locale/<lang>/LC_MESSAGES/tkpr.mo`.

### 11.1 Layout

    tkpr/
    |- i18n/__init__.py      # gettext wrapper (domain, locale dir, lang detection)
    |- locale/tkpr.pot       # translation template (generated by xgettext)
    |- locale/<lang>.po      # translations
    |- build-locale.sh       # pot / po / mo helper

At install time `i18n/__init__.py` is copied to
`/usr/local/lib/tkpr/i18n/__init__.py`, and the scripts
(`/usr/local/bin/tkprd.py`, `tkprctl.py`, `tkpr-gui.py`, `tkpr-notify.py`)
add `/usr/local/lib/tkpr` to `sys.path` (with fallback to the script
directory for running from the repository).

### 11.2 Language selection

- **Daemon notifications**: the language is taken from the child's
  session environment (`LC_ALL` / `LC_MESSAGES` / `LANG` / `LANGUAGE`,
  read from `/proc/<pid>/environ` of the graphical session). If the
  child has `LANG=C` or no locale, English is used. The daemon's own
  logs are always English.
- **CLI and GUI**: the language is taken from the parent's environment.
- **Socket responses**: the daemon returns a machine-readable `code`
  field (`permission_denied`, `user_required`, `bad_minutes`,
  `bad_rules`, `unknown_command`, `config_field`, `internal`) along
  with an English `error` string. `tkprctl` and `tkpr-gui` translate
  the known codes into the parent's language.

### 11.3 Adding a translation

    ./build-locale.sh pot              # update locale/tkpr.pot
    msginit --locale=de --input=locale/tkpr.pot --output-file=locale/de.po
    # edit locale/de.po (poedit / lokalize / manually)
    ./build-locale.sh mo               # compile to build/locale/de/LC_MESSAGES/tkpr.mo
    git add locale/de.po && git commit

`install.sh` runs `./build-locale.sh mo` and installs the `.mo` files
to `/usr/share/locale`. `gettext` is added to the apt-get install list
in `install.sh`.

### 11.4 Placeholders

Translatable strings use Python `%(name)s` / `%(name)d` formatting
(for example `"Session will end in %(warn)d min."`). `msgfmt -c`
verifies that the set of placeholders is preserved in the translation.

---

## 12. Development

Project layout:

    tkpr/
    |- tkprd.py              # daemon
    |- tkprctl.py            # CLI
    |- tkpr-notify.py        # session agent (stub)
    |- tkpr-gui.py           # parent GUI
    |- tkpr.conf.sample      # sample config
    |- i18n/__init__.py      # gettext wrapper
    |- locale/
    |  |- tkpr.pot           # translation template
    |  |- ru.po              # Russian translation
    |- build-locale.sh       # translation build helper
    |- install.sh            # installer
    |- uninstall.sh          # uninstaller
    |- README.md             # this file
    |- LICENSE               # AGPL-3.0 text

All components are written in Python 3 and use PyQt5 for the GUI.

The daemon uses a thread-safe StateStore (threading.RLock) with
one writer per field, a separate thread for session termination,
and a socket server that operates on the same in-memory state
under the same lock. There is no read-modify-write race between
the main loop and the socket server.

---

## 13. License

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
