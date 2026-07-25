# -*- coding: utf-8 -*-
"""通用 UI 组件：气泡、倒计时、Fluent 对话框与材质效果。"""

import sys
from datetime import datetime, timedelta

from PySide6.QtCore import QDate, Qt, QTimer
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QStackedWidget,
    QWidget,
)
from qfluentwidgets import (
    BodyLabel,
    CalendarPicker,
    CheckBox,
    ComboBox,
    LineEdit,
    MessageBoxBase,
    RadioButton,
    SpinBox,
)

from .constants import BUBBLE_SHOW_MS
from .utils import parse_deadline

class BubbleWidget(QWidget):
    def __init__(self, pet, on_top=True):
        super().__init__(None)
        self._pet = pet
        flags = Qt.FramelessWindowHint | Qt.Tool
        if on_top:
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.label = QLabel(self)
        self.label.setTextFormat(Qt.PlainText)
        self.label.setWordWrap(True)
        self.label.setMaximumWidth(360)
        self.label.setStyleSheet(
            "QLabel {"
            " background-color: #FFF8E7;"
            " border: 2px solid #F2C14E;"
            " border-radius: 12px;"
            " padding: 8px 12px;"
            " color: #6B4F2A;"
            " font-size: 13px;"
            " }"
        )
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)
        self.is_priority = False

    def show_text(self, text, ms=BUBBLE_SHOW_MS, priority=False):
        self.is_priority = priority
        self.label.setText(text)
        self.label.adjustSize()
        self.resize(self.label.size())
        self._hide_timer.start(ms)
        if self._pet.isVisible():
            self.show()
            self._pet.place_overlays()

    def hide(self):
        self.is_priority = False
        super().hide()

    def mousePressEvent(self, event):
        self.hide()


# ---------------------------------------------------------------------------
# 前台可视倒计时：位于桌宠正上方（上方无空间则放到正下方），不遮挡桌宠。
# ---------------------------------------------------------------------------
class CountdownWidget(QWidget):
    def __init__(self, pet, on_top=True):
        super().__init__(None)
        self._pet = pet
        flags = Qt.FramelessWindowHint | Qt.Tool
        if on_top:
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.label = QLabel(self)
        self.label.setStyleSheet(
            "QLabel {"
            " background-color: #FFEFF6;"
            " border: 2px solid #F5A8C8;"
            " border-radius: 11px;"
            " padding: 4px 12px;"
            " color: #B04A78;"
            " font-size: 13px;"
            " font-weight: bold;"
            " }"
        )
        self.set_text("--:--")

    def set_text(self, text):
        self.label.setText(text)
        self.label.adjustSize()
        self.resize(self.label.size())


# ---------------------------------------------------------------------------
# 截止日期设置对话框（Fluent）：日历点选日期 + 下拉点选时间
# （分钟颗粒度 15 分钟），全程免键盘输入；可勾选“无截止日期”仅标记为任务。
# ---------------------------------------------------------------------------
class DeadlineDialog(MessageBoxBase):
    MINUTES = ("00", "15", "30", "45")

    def __init__(self, parent=None, current=None):
        super().__init__(parent)
        self.titleLabel = QLabel("转为任务", self.widget)
        self.titleLabel.setObjectName("titleLabel")
        self.viewLayout.addWidget(self.titleLabel)

        self.date_picker = CalendarPicker(self.widget)
        self.viewLayout.addWidget(self.date_picker)

        time_row = QHBoxLayout()
        time_row.addWidget(BodyLabel("截止时间：", self.widget))
        self.hour_box = ComboBox(self.widget)
        self.hour_box.addItems(["{:02d}".format(h) for h in range(24)])
        self.minute_box = ComboBox(self.widget)
        self.minute_box.addItems(list(self.MINUTES))
        time_row.addWidget(self.hour_box)
        time_row.addWidget(BodyLabel(":", self.widget))
        time_row.addWidget(self.minute_box)
        time_row.addStretch(1)
        self.viewLayout.addLayout(time_row)

        # 预设：已有截止日期则回填；否则默认今天 + 下一个 15 分钟整点
        dt = parse_deadline(current)
        if dt is None:
            nxt = datetime.now() + timedelta(minutes=15)
            dt = nxt.replace(minute=nxt.minute // 15 * 15,
                             second=0, microsecond=0)
        self.date_picker.setDate(QDate(dt.year, dt.month, dt.day))
        self.hour_box.setCurrentIndex(dt.hour)
        self.minute_box.setCurrentIndex(dt.minute // 15)

        self.no_ddl = CheckBox("无截止日期（仅标记为任务）", self.widget)
        self.no_ddl.toggled.connect(self._toggle_pickers)
        self.viewLayout.addWidget(self.no_ddl)

        self.yesButton.setText("确定")
        self.cancelButton.setText("取消")

    def _toggle_pickers(self, checked):
        self.date_picker.setEnabled(not checked)
        self.hour_box.setEnabled(not checked)
        self.minute_box.setEnabled(not checked)

    def deadline(self):
        """确认后调用：返回 "YYYY-MM-DD HH:MM"；勾选无截止日期时返回 None。"""
        if self.no_ddl.isChecked():
            return None
        d = self.date_picker.getDate()
        return "{:04d}-{:02d}-{:02d} {}:{}".format(
            d.year(), d.month(), d.day(),
            self.hour_box.currentText(), self.minute_box.currentText(),
        )


# ---------------------------------------------------------------------------
# 创造记忆 / 设置提醒的输入对话框（Fluent）
# ---------------------------------------------------------------------------
class MemoryDialog(MessageBoxBase):
    """创造记忆：单行文本输入。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.titleLabel = QLabel("创造记忆", self.widget)
        self.titleLabel.setObjectName("titleLabel")
        self.viewLayout.addWidget(self.titleLabel)
        self.viewLayout.addWidget(BodyLabel("想让要记住什么？", self.widget))
        self.line_edit = LineEdit(self.widget)
        self.line_edit.setPlaceholderText("写点什么吧……")
        self.viewLayout.addWidget(self.line_edit)
        self.yesButton.setText("记住")
        self.cancelButton.setText("取消")

    def text(self):
        return self.line_edit.text().strip()


class ReminderDialog(MessageBoxBase):
    """设置提醒：分为“要计时”和“要闹钟”两个区块，使用堆叠控件保持尺寸稳定。"""

    MINUTES = ("{:02d}".format(m) for m in range(60))

    def __init__(self, parent=None, default_minutes=15):
        super().__init__(parent)
        self.titleLabel = QLabel("设置提醒", self.widget)
        self.titleLabel.setObjectName("titleLabel")
        self.viewLayout.addWidget(self.titleLabel)

        # 模式选择
        mode_row = QHBoxLayout()
        self.timer_radio = RadioButton("要计时", self.widget)
        self.alarm_radio = RadioButton("要闹钟", self.widget)
        self.timer_radio.setChecked(True)
        self.timer_radio.toggled.connect(self._on_mode_changed)
        self.alarm_radio.toggled.connect(self._on_mode_changed)
        mode_row.addWidget(self.timer_radio)
        mode_row.addWidget(self.alarm_radio)
        mode_row.addStretch(1)
        self.viewLayout.addLayout(mode_row)

        # 使用 QStackedWidget 固定面板尺寸，模式切换时控件不会位移
        self.stack = QStackedWidget(self.widget)
        self.viewLayout.addWidget(self.stack)

        # 要计时
        self.timer_widget = QWidget(self.widget)
        t = QHBoxLayout(self.timer_widget)
        t.setContentsMargins(0, 0, 0, 0)
        t.addWidget(BodyLabel("倒计时分钟数：", self.timer_widget))
        self.spin = SpinBox(self.timer_widget)
        self.spin.setRange(1, 24 * 60)
        self.spin.setValue(default_minutes)
        t.addWidget(self.spin)
        t.addStretch(1)
        self.stack.addWidget(self.timer_widget)

        # 要闹钟
        self.alarm_widget = QWidget(self.widget)
        a = QHBoxLayout(self.alarm_widget)
        a.setContentsMargins(0, 0, 0, 0)
        a.addWidget(BodyLabel("闹钟时刻：", self.alarm_widget))
        self.hour_box = ComboBox(self.alarm_widget)
        self.hour_box.addItems(["{:02d}".format(h) for h in range(24)])
        self.minute_box = ComboBox(self.alarm_widget)
        self.minute_box.addItems(["{:02d}".format(m) for m in range(60)])
        a.addWidget(self.hour_box)
        a.addWidget(BodyLabel(":", self.alarm_widget))
        a.addWidget(self.minute_box)
        a.addStretch(1)
        self.stack.addWidget(self.alarm_widget)

        # 默认下一个整分钟
        nxt = datetime.now() + timedelta(minutes=1)
        nxt = nxt.replace(second=0, microsecond=0)
        self.hour_box.setCurrentIndex(nxt.hour)
        self.minute_box.setCurrentIndex(nxt.minute)

        self.yesButton.setText("开始")
        self.cancelButton.setText("取消")
        self._on_mode_changed()

    def _on_mode_changed(self, _=None):
        self.stack.setCurrentIndex(0 if self.timer_radio.isChecked() else 1)

    def is_timer(self):
        return self.timer_radio.isChecked()

    def end_time(self):
        """返回目标提醒时刻（datetime）。"""
        if self.is_timer():
            return datetime.now() + timedelta(minutes=self.spin.value())
        hour = int(self.hour_box.currentText())
        minute = int(self.minute_box.currentText())
        now = datetime.now()
        target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if target <= now:
            target += timedelta(days=1)
        return target


# ---------------------------------------------------------------------------
# 记忆 / 待办清单窗口（Fluent）：便签条样式收纳全部记忆，
# 支持转任务、完成、删除、拖拽排序、右键复制。
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Fluent 材质（毛玻璃/亚克力）
# ---------------------------------------------------------------------------
def _apply_material(widget):
    """为独立窗口尝试启用 Windows 11 DWM 亚克力背景效果。

    不再设置背景色或开启透明属性，避免黑底/灰底问题。
    调用方应自行设置合适的背景色。
    """
    try:
        import ctypes

        hwnd = int(widget.winId())
        if hwnd and sys.platform == "win32":
            DWMWA_SYSTEMBACKDROP_TYPE = 38
            DWMSBT_TRANSIENTWINDOW = 3
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd,
                DWMWA_SYSTEMBACKDROP_TYPE,
                ctypes.byref(ctypes.c_int(DWMSBT_TRANSIENTWINDOW)),
                ctypes.sizeof(ctypes.c_int),
            )
    except Exception:
        pass

