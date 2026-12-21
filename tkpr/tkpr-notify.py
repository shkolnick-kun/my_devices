#!/usr/bin/env python3
# /usr/local/bin/tkpr-notify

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

import sys, os, signal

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
            "tkpr-notify: cannot find the 'i18n' package. "
            "Install it to /usr/local/lib/tkpr/i18n or run from the repository.\n"
        )
        sys.exit(1)

_setup_path()
import i18n as _i18n

_trans = _i18n.setup()
_ = _trans.gettext

from PyQt5.QtWidgets import QApplication, QDialog, QVBoxLayout, QLabel, QPushButton
from PyQt5.QtCore import QTimer, Qt

class WarnDialog(QDialog):
    def __init__(self, minutes=5):
        super().__init__()
        self.setWindowTitle(_("Time is up"))
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.Dialog)
        self.setFixedSize(400, 200)
        layout = QVBoxLayout()
        self.label = QLabel(_("Session will end in %(m)d min.\nSave your work.")
                            % {"m": minutes})
        self.label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.label)
        btn = QPushButton(_("OK"))
        btn.clicked.connect(self.accept)
        layout.addWidget(btn)
        self.setLayout(layout)
        self.remaining = minutes * 60
        self.timer = QTimer()
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000)

    def tick(self):
        self.remaining -= 1
        if self.remaining <= 0:
            self.accept()
            return
        m, s = divmod(self.remaining, 60)
        self.label.setText(_("Session will end in %(m)d:%(s)02d\nSave your work.")
                           % {"m": m, "s": s})

def show_dialog(signum, frame):
    app = QApplication.instance() or QApplication(sys.argv)
    d = WarnDialog(5)
    d.exec_()

if __name__ == "__main__":
    signal.signal(signal.SIGUSR1, show_dialog)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    # Stub: the daemon currently sends notifications via notify-send.
    # The agent is kept for future structured events.
    sys.exit(app.exec_())
