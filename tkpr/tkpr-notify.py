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
from PyQt5.QtWidgets import QApplication, QDialog, QVBoxLayout, QLabel, QPushButton
from PyQt5.QtCore import QTimer, Qt

class WarnDialog(QDialog):
    def __init__(self, minutes=5):
        super().__init__()
        self.setWindowTitle("Time is up")
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.Dialog)
        self.setFixedSize(400, 200)
        layout = QVBoxLayout()
        self.label = QLabel(f"Session will end in {minutes} min.\nSave your work.")
        self.label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.label)
        btn = QPushButton("OK")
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
        self.label.setText(f"Session will end in {m}:{s:02d}\nSave your work.")

def show_dialog(signum, frame):
    app = QApplication.instance() or QApplication(sys.argv)
    d = WarnDialog(5)
    d.exec_()

if __name__ == "__main__":
    signal.signal(signal.SIGUSR1, show_dialog)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    # Just wait for signals; for real operation an event loop is needed.
    # In the simplified version the agent is not needed if the daemon kills
    # the session itself. Left as a stub.
    sys.exit(app.exec_())
