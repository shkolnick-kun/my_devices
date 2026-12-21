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

import os, sys, json, socket, struct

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
            "tkpr-gui: cannot find the 'i18n' package. "
            "Install it to /usr/local/lib/tkpr/i18n or run from the repository.\n"
        )
        sys.exit(1)

_setup_path()
import i18n as _i18n

_trans = _i18n.setup()
_ = _trans.gettext
ngettext = _trans.ngettext

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QComboBox, QPushButton, QLabel, QDialog, QDialogButtonBox,
    QRadioButton, QCheckBox, QButtonGroup, QGroupBox, QFormLayout,
    QSpinBox, QTimeEdit, QScrollArea, QMessageBox, QFrame,
    QTabWidget, QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView,
)
from PyQt5.QtCore import QTimer, QTime, Qt

SOCK = "/run/tkpr.sock"
CONF = "/etc/tkpr/tkpr.conf"

DAYS = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
DAY_LABELS = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]

# --- Socket ---
def _recv_exact(s, n):
    buf = b""
    while len(buf) < n:
        chunk = s.recv(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf

def send(req, timeout=5):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(SOCK)
        payload = json.dumps(req).encode()
        s.sendall(struct.pack(">I", len(payload)) + payload)
        hdr = _recv_exact(s, 4)
        if hdr is None:
            raise RuntimeError("connection closed by daemon")
        (length,) = struct.unpack(">I", hdr)
        data = _recv_exact(s, length)
        if data is None:
            raise RuntimeError("connection closed by daemon")
    finally:
        s.close()
    return json.loads(data.decode())

def _err_text(resp):
    code = resp.get("code")
    if code == "permission_denied":
        return _("Permission denied")
    if code == "user_required":
        return _("User is required")
    if code == "bad_minutes":
        return _("MINUTES must be an integer")
    if code == "bad_rules":
        return _("Invalid rules")
    if code == "unknown_command":
        return _("Unknown command")
    return resp.get("error", _("unknown error"))

# --- Time helpers ---
def minutes_to_qtime(m):
    return QTime((m // 60) % 24, m % 60)

def qtime_to_minutes(t):
    return t.hour() * 60 + t.minute()

def format_minutes(m):
    return f"{m // 60:02d}:{m % 60:02d}"

def format_days(days):
    if days == "Al":
        return _("All days")
    if days == "Wk":
        return _("Weekdays")
    return ",".join(DAY_LABELS[DAYS.index(d)] for d in days if d in DAYS)

def format_intervals(intervals):
    if not intervals:
        return _("all day")
    return ", ".join(f"{format_minutes(s)}–{format_minutes(e)}" for s, e in intervals)

# --- Rule card dialog ---
class RuleDialog(QDialog):
    """Edit a single rule."""

    def __init__(self, rule, parent=None):
        super().__init__(parent)
        self.setWindowTitle(_("Rule"))
        self.setMinimumWidth(520)

        layout = QVBoxLayout()

        # Days
        days_box = QGroupBox(_("Days"))
        days_layout = QVBoxLayout()
        self.rb_all = QRadioButton(_("All days"))
        self.rb_week = QRadioButton(_("Weekdays (Mon–Fri)"))
        self.rb_custom = QRadioButton(_("Custom:"))
        self.day_group = QButtonGroup(self)
        self.day_group.addButton(self.rb_all, 0)
        self.day_group.addButton(self.rb_week, 1)
        self.day_group.addButton(self.rb_custom, 2)
        rb_layout = QHBoxLayout()
        rb_layout.addWidget(self.rb_all)
        rb_layout.addWidget(self.rb_week)
        rb_layout.addWidget(self.rb_custom)
        rb_layout.addStretch()
        days_layout.addLayout(rb_layout)
        cb_layout = QHBoxLayout()
        self.day_checks = []
        for label in DAY_LABELS:
            cb = QCheckBox(label)
            self.day_checks.append(cb)
            cb_layout.addWidget(cb)
        cb_layout.addStretch()
        days_layout.addLayout(cb_layout)
        days_box.setLayout(days_layout)
        layout.addWidget(days_box)

        # Intervals
        iv_box = QGroupBox(_("Allowed time"))
        iv_layout = QVBoxLayout()
        self.iv_container = QWidget()
        self.iv_rows_layout = QVBoxLayout()
        self.iv_rows_layout.setContentsMargins(0, 0, 0, 0)
        self.iv_rows_layout.setSpacing(4)
        self.iv_container.setLayout(self.iv_rows_layout)
        self.iv_scroll = QScrollArea()
        self.iv_scroll.setWidgetResizable(True)
        self.iv_scroll.setWidget(self.iv_container)
        self.iv_scroll.setMinimumHeight(110)
        iv_layout.addWidget(self.iv_scroll)
        self.btn_add_iv = QPushButton(_("+ Add interval"))
        self.btn_add_iv.clicked.connect(lambda: self._add_interval_row())
        iv_layout.addWidget(self.btn_add_iv)
        iv_box.setLayout(iv_layout)
        layout.addWidget(iv_box)

        # Limits
        limits_box = QGroupBox(_("Limits"))
        form = QFormLayout()
        self.sp_maxday = QSpinBox()
        self.sp_maxday.setRange(0, 1440)
        self.sp_maxday.setSuffix(_(" min"))
        self.sp_maxday.setSpecialValueText(_("no limit"))
        self.sp_maxidle = QSpinBox()
        self.sp_maxidle.setRange(0, 600)
        self.sp_maxidle.setSuffix(_(" min"))
        self.sp_maxidle.setSpecialValueText(_("off"))
        self.sp_warn = QSpinBox()
        self.sp_warn.setRange(1, 60)
        self.sp_warn.setSuffix(_(" min"))
        self.sp_notify = QSpinBox()
        self.sp_notify.setRange(0, 240)
        self.sp_notify.setSuffix(_(" min"))
        self.sp_notify.setSpecialValueText(_("off"))
        form.addRow(_("Daily limit:"), self.sp_maxday)
        form.addRow(_("Idle timeout:"), self.sp_maxidle)
        form.addRow(_("Warn before:"), self.sp_warn)
        form.addRow(_("Notify every:"), self.sp_notify)
        limits_box.setLayout(form)
        layout.addWidget(limits_box)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText(_("Save"))
        buttons.button(QDialogButtonBox.Cancel).setText(_("Cancel"))
        buttons.accepted.connect(self._on_save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.setLayout(layout)
        self.day_group.buttonClicked.connect(self._update_day_checks)
        self._load_rule(rule)
        self._update_day_checks()

    def _load_rule(self, rule):
        if not rule:
            self.rb_all.setChecked(True)
            self.sp_maxday.setValue(0)
            self.sp_maxidle.setValue(0)
            self.sp_warn.setValue(5)
            self.sp_notify.setValue(0)
            self._add_interval_row(480, 1200)
            return
        days = rule.get("days")
        if days == "Al":
            self.rb_all.setChecked(True)
        elif days == "Wk":
            self.rb_week.setChecked(True)
        else:
            self.rb_custom.setChecked(True)
            for d in days or []:
                if d in DAYS:
                    self.day_checks[DAYS.index(d)].setChecked(True)
        for s, e in rule.get("intervals") or []:
            self._add_interval_row(s, e)
        self.sp_maxday.setValue(int(rule.get("maxday", 0)))
        self.sp_maxidle.setValue(int(rule.get("maxidle", 0)))
        self.sp_warn.setValue(max(1, int(rule.get("warn", 5))))
        self.sp_notify.setValue(int(rule.get("notify", 0)))

    def _update_day_checks(self):
        custom = self.rb_custom.isChecked()
        for cb in self.day_checks:
            cb.setEnabled(custom)

    def _add_interval_row(self, start_min=480, end_min=1200):
        row = QWidget()
        h = QHBoxLayout()
        h.setContentsMargins(0, 0, 0, 0)
        te_from = QTimeEdit()
        te_from.setDisplayFormat("HH:mm")
        te_from.setTime(minutes_to_qtime(start_min))
        te_to = QTimeEdit()
        te_to.setDisplayFormat("HH:mm")
        te_to.setTime(minutes_to_qtime(end_min))
        btn_del = QPushButton("✕")
        btn_del.setFixedWidth(28)
        h.addWidget(QLabel(_("from")))
        h.addWidget(te_from)
        h.addWidget(QLabel(_("to")))
        h.addWidget(te_to)
        h.addStretch()
        h.addWidget(btn_del)
        row.setLayout(h)
        row._te_from = te_from
        row._te_to = te_to
        btn_del.clicked.connect(lambda: self._remove_interval_row(row))
        self.iv_rows_layout.addWidget(row)

    def _remove_interval_row(self, row):
        self.iv_rows_layout.removeWidget(row)
        row.deleteLater()

    def _collect_intervals(self):
        intervals = []
        for i in range(self.iv_rows_layout.count()):
            w = self.iv_rows_layout.itemAt(i).widget()
            if w is None:
                continue
            s = qtime_to_minutes(w._te_from.time())
            e = qtime_to_minutes(w._te_to.time())
            if e <= s:
                return None, _("Interval %(i)d: end must be later than start.") % {"i": i + 1}
            intervals.append([s, e])
        return intervals, None

    def _collect_days(self):
        if self.rb_all.isChecked():
            return "Al"
        if self.rb_week.isChecked():
            return "Wk"
        return [DAYS[i] for i, cb in enumerate(self.day_checks) if cb.isChecked()]

    def _on_save(self):
        days = self._collect_days()
        if isinstance(days, list) and not days:
            QMessageBox.warning(self, _("Error"), _("Select at least one day."))
            return
        intervals, err = self._collect_intervals()
        if err:
            QMessageBox.warning(self, _("Error"), err)
            return
        self._result = {
            "days": days,
            "intervals": intervals,
            "maxidle": self.sp_maxidle.value(),
            "maxday": self.sp_maxday.value(),
            "warn": self.sp_warn.value(),
            "notify": self.sp_notify.value(),
        }
        self.accept()

    def result_rule(self):
        return getattr(self, "_result", None)

# --- Users tab ---
class UsersTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._users = []

        layout = QVBoxLayout()

        top = QHBoxLayout()
        top.addWidget(QLabel(_("User:")))
        self.combo = QComboBox()
        self.combo.setMinimumWidth(280)
        self.combo.currentIndexChanged.connect(self._on_user_changed)
        top.addWidget(self.combo, 1)
        btn_refresh = QPushButton(_("Refresh"))
        btn_refresh.clicked.connect(self.refresh)
        top.addWidget(btn_refresh)
        layout.addLayout(top)

        card = QFrame()
        card.setFrameShape(QFrame.StyledPanel)
        card_layout = QVBoxLayout()
        self.lbl_usage = QLabel("—")
        self.lbl_quota = QLabel("—")
        self.lbl_extra = QLabel("—")
        self.lbl_remain = QLabel("—")
        card_layout.addWidget(self.lbl_usage)
        card_layout.addWidget(self.lbl_quota)
        card_layout.addWidget(self.lbl_extra)
        card_layout.addWidget(self.lbl_remain)
        card.setLayout(card_layout)
        layout.addWidget(card)

        bonus = QHBoxLayout()
        bonus.addWidget(QLabel(_("Bonus:")))
        for mins in (15, 30, 60):
            b = QPushButton(_("+%(n)d min") % {"n": mins})
            b.clicked.connect(lambda _=False, m=mins: self.change_extra(m))
            bonus.addWidget(b)
        b = QPushButton(_("−%(n)d min") % {"n": 10})
        b.clicked.connect(lambda: self.change_extra(-10))
        bonus.addWidget(b)
        bonus.addStretch()
        layout.addLayout(bonus)

        layout.addWidget(QLabel(_("User rules:")))
        self.rules_table = QTableWidget(0, 6)
        self.rules_table.setHorizontalHeaderLabels([
            _("Days"), _("Intervals"), _("Limit"),
            _("Idle"), _("Warn"), _("Notify"),
        ])
        self.rules_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.rules_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.rules_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.rules_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        layout.addWidget(self.rules_table)

        rbtns = QHBoxLayout()
        self.btn_edit_rule = QPushButton(_("Edit rule…"))
        self.btn_edit_rule.clicked.connect(self.edit_rule)
        self.btn_add_rule = QPushButton(_("+ Add rule"))
        self.btn_add_rule.clicked.connect(self.add_rule)
        self.btn_del_rule = QPushButton(_("Delete rule"))
        self.btn_del_rule.clicked.connect(self.delete_rule)
        rbtns.addWidget(self.btn_edit_rule)
        rbtns.addWidget(self.btn_add_rule)
        rbtns.addWidget(self.btn_del_rule)
        rbtns.addStretch()
        layout.addLayout(rbtns)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        layout.addStretch()
        self.setLayout(layout)
        self.refresh()

    def refresh(self):
        try:
            resp = send({"cmd": "users"})
        except Exception as e:
            self.status.setText(_("Error talking to daemon: %(err)s") % {"err": e})
            return
        if not resp.get("ok"):
            self.status.setText(_("Error: %(err)s") % {"err": _err_text(resp)})
            return
        self._users = resp.get("users", [])
        current = self.combo.currentData()
        self.combo.blockSignals(True)
        self.combo.clear()
        for u in self._users:
            display = u.get("display") or u["user"]
            label = f"{display} ({u['user']})"
            if u.get("has_rule"):
                label += "  " + _("[personal]")
            elif u.get("is_wildcard"):
                label += "  " + _("[wildcard]")
            self.combo.addItem(label, u["user"])
        if current is not None:
            idx = self.combo.findData(current)
            if idx >= 0:
                self.combo.setCurrentIndex(idx)
        self.combo.blockSignals(False)
        self._on_user_changed()
        self.status.setText(
            ngettext("Users: %(n)d", "Users: %(n)d", len(self._users))
            % {"n": len(self._users)})

    def _on_user_changed(self):
        user = self.combo.currentData()
        if not user:
            self._clear_card()
            return
        try:
            lst = send({"cmd": "list"})
            gr = send({"cmd": "get_rules", "user": user})
        except Exception as e:
            self.status.setText(_("Error talking to daemon: %(err)s") % {"err": e})
            return
        entry = None
        if lst.get("ok"):
            for u in lst.get("users", []):
                if u["user"] == user:
                    entry = u
                    break
        if entry is None:
            self.lbl_usage.setText(_("Used today: —"))
            self.lbl_quota.setText(_("Daily limit: —"))
            self.lbl_extra.setText(_("Bonus: —"))
            self.lbl_remain.setText(_("Remaining: —"))
        else:
            usage = int(entry.get("usage", 0))
            extra = int(entry.get("extra", 0))
            maxday = int(entry.get("maxday", 0))
            quota = (maxday + extra) if maxday > 0 else None
            remain = max(0, quota - usage) if quota is not None else None
            self.lbl_usage.setText(_("Used today: %(n)d min") % {"n": usage})
            self.lbl_quota.setText(
                _("Daily limit: %(n)d min") % {"n": maxday} if maxday > 0
                else _("Daily limit: no limit"))
            self.lbl_extra.setText(_("Bonus: %(n)d min") % {"n": extra})
            self.lbl_remain.setText(
                _("Remaining: %(n)d min") % {"n": remain}
                if remain is not None else _("Remaining: —"))

        rules = gr.get("rules") if gr.get("ok") else []
        self._fill_rules_table(rules)

    def _fill_rules_table(self, rules):
        self.rules_table.setRowCount(0)
        for r in rules:
            row = self.rules_table.rowCount()
            self.rules_table.insertRow(row)
            self.rules_table.setItem(row, 0, QTableWidgetItem(format_days(r["days"])))
            self.rules_table.setItem(row, 1, QTableWidgetItem(format_intervals(r["intervals"])))
            self.rules_table.setItem(row, 2, QTableWidgetItem(str(r["maxday"])))
            self.rules_table.setItem(row, 3, QTableWidgetItem(str(r["maxidle"])))
            self.rules_table.setItem(row, 4, QTableWidgetItem(str(r["warn"])))
            self.rules_table.setItem(row, 5, QTableWidgetItem(str(r["notify"])))

    def _clear_card(self):
        self.lbl_usage.setText("—")
        self.lbl_quota.setText("—")
        self.lbl_extra.setText("—")
        self.lbl_remain.setText("—")
        self.rules_table.setRowCount(0)

    def change_extra(self, mins):
        user = self.combo.currentData()
        if not user:
            self.status.setText(_("Select a user."))
            return
        try:
            resp = send({"cmd": "add_extra", "user": user, "minutes": mins})
        except Exception as e:
            self.status.setText(_("Error talking to daemon: %(err)s") % {"err": e})
            return
        if not resp.get("ok"):
            self.status.setText(_("Error: %(err)s") % {"err": _err_text(resp)})
            return
        self._on_user_changed()
        self.status.setText(_("Bonus updated: extra=%(n)d") % {"n": resp.get("extra")})

    def _current_rules(self):
        user = self.combo.currentData()
        if not user:
            return None, None
        try:
            gr = send({"cmd": "get_rules", "user": user})
        except Exception as e:
            self.status.setText(_("Error talking to daemon: %(err)s") % {"err": e})
            return None, None
        return user, gr.get("rules", []) if gr.get("ok") else []

    def edit_rule(self):
        user, rules = self._current_rules()
        if not user:
            return
        row = self.rules_table.currentRow()
        if row < 0 or row >= len(rules):
            self.status.setText(_("Select a rule in the table."))
            return
        dlg = RuleDialog(rules[row], self)
        if dlg.exec_() != QDialog.Accepted:
            return
        new_rule = dlg.result_rule()
        if new_rule is None:
            return
        rules[row] = new_rule
        self._save_rules(user, rules)

    def add_rule(self):
        user, rules = self._current_rules()
        if not user:
            return
        dlg = RuleDialog(None, self)
        if dlg.exec_() != QDialog.Accepted:
            return
        new_rule = dlg.result_rule()
        if new_rule is None:
            return
        rules.append(new_rule)
        self._save_rules(user, rules)

    def delete_rule(self):
        user, rules = self._current_rules()
        if not user:
            return
        row = self.rules_table.currentRow()
        if row < 0 or row >= len(rules):
            self.status.setText(_("Select a rule in the table."))
            return
        del rules[row]
        self._save_rules(user, rules)

    def _save_rules(self, user, rules):
        try:
            resp = send({"cmd": "set_rules", "user": user, "rules": rules})
        except Exception as e:
            self.status.setText(_("Error talking to daemon: %(err)s") % {"err": e})
            return
        if not resp.get("ok"):
            self.status.setText(_("Error: %(err)s") % {"err": _err_text(resp)})
            return
        self._on_user_changed()
        self.status.setText(_("Rules saved."))

# --- Wildcard tab ---
class WildcardTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._rules = []

        layout = QVBoxLayout()
        layout.addWidget(QLabel(_("Wildcard rules (for all users without a personal rule for today):")))

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels([
            _("Days"), _("Intervals"), _("Limit"),
            _("Idle"), _("Warn"), _("Notify"),
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        layout.addWidget(self.table)

        btns = QHBoxLayout()
        btn_refresh = QPushButton(_("Refresh"))
        btn_refresh.clicked.connect(self.refresh)
        btn_edit = QPushButton(_("Edit…"))
        btn_edit.clicked.connect(self.edit_rule)
        btn_add = QPushButton(_("+ Add"))
        btn_add.clicked.connect(self.add_rule)
        btn_del = QPushButton(_("Delete"))
        btn_del.clicked.connect(self.delete_rule)
        btns.addWidget(btn_refresh)
        btns.addWidget(btn_edit)
        btns.addWidget(btn_add)
        btns.addWidget(btn_del)
        btns.addStretch()
        layout.addLayout(btns)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        layout.addStretch()
        self.setLayout(layout)
        self.refresh()

    def refresh(self):
        try:
            resp = send({"cmd": "get_wildcard_rules"})
        except Exception as e:
            self.status.setText(_("Error talking to daemon: %(err)s") % {"err": e})
            return
        if not resp.get("ok"):
            self.status.setText(_("Error: %(err)s") % {"err": _err_text(resp)})
            return
        self._rules = resp.get("rules", [])
        self.table.setRowCount(0)
        for r in self._rules:
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(format_days(r["days"])))
            self.table.setItem(row, 1, QTableWidgetItem(format_intervals(r["intervals"])))
            self.table.setItem(row, 2, QTableWidgetItem(str(r["maxday"])))
            self.table.setItem(row, 3, QTableWidgetItem(str(r["maxidle"])))
            self.table.setItem(row, 4, QTableWidgetItem(str(r["warn"])))
            self.table.setItem(row, 5, QTableWidgetItem(str(r["notify"])))
        self.status.setText(
            ngettext("Wildcard rules: %(n)d", "Wildcard rules: %(n)d", len(self._rules))
            % {"n": len(self._rules)})

    def edit_rule(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self._rules):
            self.status.setText(_("Select a rule."))
            return
        dlg = RuleDialog(self._rules[row], self)
        if dlg.exec_() != QDialog.Accepted:
            return
        new_rule = dlg.result_rule()
        if new_rule is None:
            return
        self._rules[row] = new_rule
        self._save()

    def add_rule(self):
        dlg = RuleDialog(None, self)
        if dlg.exec_() != QDialog.Accepted:
            return
        new_rule = dlg.result_rule()
        if new_rule is None:
            return
        self._rules.append(new_rule)
        self._save()

    def delete_rule(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self._rules):
            self.status.setText(_("Select a rule."))
            return
        del self._rules[row]
        self._save()

    def _save(self):
        try:
            resp = send({"cmd": "set_wildcard_rules", "rules": self._rules})
        except Exception as e:
            self.status.setText(_("Error talking to daemon: %(err)s") % {"err": e})
            return
        if not resp.get("ok"):
            self.status.setText(_("Error: %(err)s") % {"err": _err_text(resp)})
            return
        self.refresh()
        self.status.setText(_("Wildcard rules saved."))

# --- Main window ---
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(_("Tkpr — Parental Control"))
        self.resize(820, 620)

        tabs = QTabWidget()
        self.users_tab = UsersTab()
        self.wildcard_tab = WildcardTab()
        tabs.addTab(self.users_tab, _("Users"))
        tabs.addTab(self.wildcard_tab, _("Wildcard rules"))
        self.setCentralWidget(tabs)

        self.timer = QTimer()
        self.timer.timeout.connect(self.users_tab._on_user_changed)
        self.timer.start(30000)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    w = MainWindow()
    w.show()
    sys.exit(app.exec_())
