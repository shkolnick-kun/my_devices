#!/usr/bin/env python3
# /usr/local/bin/tkpr-gui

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

import sys, json, subprocess
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                             QHBoxLayout, QListWidget, QPushButton, QLabel,
                             QSpinBox, QMessageBox, QInputDialog)
from PyQt5.QtCore import QTimer

def call_tkprctl(args):
    try:
        out = subprocess.check_output(["pkexec", "tkprctl"] + args, text=True, timeout=10)
        return json.loads(out) if args[0] == "list" else out
    except Exception as e:
        return {"error": str(e)}

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Tkpr — Родительский контроль")
        self.resize(500, 400)
        central = QWidget()
        layout = QVBoxLayout()
        self.list = QListWidget()
        layout.addWidget(QLabel("Пользователи:"))
        layout.addWidget(self.list)
        hbox = QHBoxLayout()
        self.btn_add = QPushButton("+30 мин")
        self.btn_add.clicked.connect(self.add_time)
        self.btn_refresh = QPushButton("Обновить")
        self.btn_refresh.clicked.connect(self.refresh)
        hbox.addWidget(self.btn_add)
        hbox.addWidget(self.btn_refresh)
        layout.addLayout(hbox)
        self.status = QLabel("")
        layout.addWidget(self.status)
        central.setLayout(layout)
        self.setCentralWidget(central)
        self.refresh()
        self.timer = QTimer()
        self.timer.timeout.connect(self.refresh)
        self.timer.start(30000)

    def refresh(self):
        data = call_tkprctl(["list"])
        if not isinstance(data, dict) or not data.get("ok"):
            self.status.setText(f"Ошибка: {data}")
            return
        self.list.clear()
        for u in data.get("users", []):
            remain = u["maxday"] + u["extra"] - u["usage"]
            self.list.addItem(f"{u['user']} — осталось {remain} мин (исп. {u['usage']})")

    def add_time(self):
        item = self.list.currentItem()
        if not item: return
        user = item.text().split(" — ")[0]
        mins, ok = QInputDialog.getInt(self, "Добавить время", "Минуты:", 30, 1, 180)
        if ok:
            out = call_tkprctl(["add-extra", user, str(mins)])
            self.status.setText(str(out))
            self.refresh()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    w = MainWindow()
    w.show()
    sys.exit(app.exec_())
