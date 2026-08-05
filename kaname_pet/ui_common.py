# -*- coding: utf-8 -*-
"""通用 UI 组件：气泡、倒计时、Fluent 对话框与材质效果。"""

import sys
import os
import random
from datetime import datetime, timedelta

from PySide6.QtCore import (
    QDate,
    QPoint,
    QPropertyAnimation,
    QEasingCurve,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QStackedWidget,
    QVBoxLayout,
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
    StrongBodyLabel,
)

from .constants import BUBBLE_SHOW_MS, RAISE_PANEL_COLOR
from .utils import parse_deadline, resource_path

class BubbleWidget(QWidget):
    hidden = Signal()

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
        # 设定最小/最大宽度，保证气泡为宽 > 高的扁长方形，不出现近正方形
        self.label.setMinimumWidth(220)
        self.label.setMaximumWidth(420)
        self.label.setAlignment(Qt.AlignCenter)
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
        was_priority = self.is_priority
        self.is_priority = False
        super().hide()
        self.hidden.emit()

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

    # 闹钟分钟仅可选 5 的倍数（00, 05, ..., 55）
    MINUTES = tuple("{:02d}".format(m) for m in range(0, 60, 5))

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
        self.minute_box.addItems(list(self.MINUTES))
        a.addWidget(self.hour_box)
        a.addWidget(BodyLabel(":", self.alarm_widget))
        a.addWidget(self.minute_box)
        a.addStretch(1)
        self.stack.addWidget(self.alarm_widget)

        # 默认 5 分钟后的下一个 5 分钟整点
        nxt = datetime.now() + timedelta(minutes=5)
        self.hour_box.setCurrentIndex(nxt.hour)
        self.minute_box.setCurrentIndex(nxt.minute // 5)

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



# ---------------------------------------------------------------------------
# 数值变化短暂浮现：+/- 数值文字，向上飘动并淡出。
# ---------------------------------------------------------------------------
class FloatingTextWidget(QWidget):
    """在桌宠附近显示如 '+3 友情' 的浮层，向上淡出后自删。"""

    LABEL_NAMES = {
        "stamina": "行动力",
        "satiety": "饱腹度",
        "friendship": "友情点",
        "exp": "经验值",
    }

    def __init__(self, pet, changes, on_top=True, stack_index=0):
        super().__init__(None)
        self._pet = pet
        self._stack_index = stack_index
        flags = Qt.FramelessWindowHint | Qt.Tool
        if on_top:
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground)

        texts = []
        for key, label in self.LABEL_NAMES.items():
            if key in changes:
                delta = changes[key]
                sign = "+" if delta > 0 else ""
                if abs(delta - round(delta)) < 1e-9:
                    num = str(int(round(delta)))
                else:
                    # 小数收益（如友情 +0.05）按实际值显示，去掉多余的 0
                    num = ("%.2f" % delta).rstrip("0").rstrip(".")
                texts.append("{}{} {}".format(sign, num, label))
        if not texts:
            texts.append("……")

        FIXED_WIDTH = 100
        self.setFixedWidth(FIXED_WIDTH)

        self.label = QLabel("\n".join(texts), self)
        self.label.setTextFormat(Qt.PlainText)
        self.label.setWordWrap(False)
        self.label.setFixedWidth(FIXED_WIDTH)
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setStyleSheet(
            "QLabel {"
            " background-color: rgba(246, 246, 248, 230);"
            " border: 1px solid #96b5dd;"
            " border-radius: 8px;"
            " padding: 4px 10px;"
            " color: #4a6a99;"
            " font-size: 10px;"
            " font-weight: bold;"
            " }"
        )
        self.label.adjustSize()
        self.resize(FIXED_WIDTH, self.label.height())

        self._place_near_pet()
        self.show()
        self.raise_()
        self._start_float()

    def _place_near_pet(self):
        if not self._pet or not self._pet.isVisible():
            return
        geo = self._pet.frameGeometry()
        # 起始位置：小面板底部与桌宠本体底部严格对齐，从右下角水平向右展开
        x = geo.right()
        y = geo.bottom() - self.height()
        self.move(x, y)

    def _start_float(self):
        start = self.pos()
        # 目标漂移 67.5px；QPoint 使用整数坐标，取整为 68px
        end = start - QPoint(0, 68)

        # 位移动画：3 秒匀速向上漂移约 67.5px（半格桌宠高度）
        self._anim = QPropertyAnimation(self, b"pos", self)
        self._anim.setDuration(3000)
        self._anim.setStartValue(start)
        self._anim.setEndValue(end)
        self._anim.setEasingCurve(QEasingCurve.Type.Linear)
        self._anim.start()

        # 透明渐变：同步从完全不透明到完全透明，抵达最高点时恰好不可见
        self._opacity_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._opacity_anim.setDuration(3000)
        self._opacity_anim.setStartValue(1.0)
        self._opacity_anim.setEndValue(0.0)
        self._opacity_anim.setEasingCurve(QEasingCurve.Type.Linear)
        self._opacity_anim.start()

        QTimer.singleShot(3000, self.deleteLater)


# ---------------------------------------------------------------------------
# 养成面板：Alt + 左键打开，半透明气泡，显示四根进度条与等级。
# ---------------------------------------------------------------------------
class RoundedProgressBar(QWidget):
    """两端圆角的进度条，替代 QProgressBar 避免右端被截成方形。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._value = 0
        self.setFixedHeight(8)
        self.setMinimumWidth(40)

    def setValue(self, value):
        value = max(0, min(100, int(value)))
        if value != self._value:
            self._value = value
            self.update()

    def value(self):
        return self._value

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        r = self.height() / 2.0
        rect = self.rect()
        # 背景槽
        painter.setBrush(QColor(255, 255, 255, 120))
        painter.drawRoundedRect(rect, r, r)
        # 填充条：保证宽度至少为高度，短进度也能画出完整圆角
        if self._value > 0:
            fill_w = max(self.height(), int(rect.width() * self._value / 100.0))
            fill_rect = rect.adjusted(0, 0, fill_w - rect.width(), 0)
            painter.setBrush(QColor("#ffffff"))
            painter.drawRoundedRect(fill_rect, r, r)
        painter.end()


class RaisePanel(QWidget):
    """半透明养成数据面板，不自动关闭，再次 Alt+左键切换。"""

    def __init__(self, pet, on_top=True):
        super().__init__(None)
        self._pet = pet
        flags = Qt.FramelessWindowHint | Qt.Tool | Qt.WindowTransparentForInput
        if on_top:
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

        self.setStyleSheet(
            "QLabel { color: #ffffff; background-color: transparent; }"
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(8)

        # 顶部一行：左侧等级，右侧特殊台词解锁（音符 + 说明）
        header = QHBoxLayout()
        header.setSpacing(8)
        self.level_label = StrongBodyLabel(self)
        self.level_label.setStyleSheet("color: #ffffff; background-color: transparent;")
        header.addWidget(self.level_label, alignment=Qt.AlignLeft | Qt.AlignVCenter)
        header.addStretch(1)

        bond_layout = QVBoxLayout()
        bond_layout.setSpacing(1)
        bond_layout.setContentsMargins(0, 0, 0, 0)

        # 特殊台词解锁：9 个音符表示友情阶段解锁进度，已解锁白色、未解锁灰色
        note_row = QHBoxLayout()
        note_row.setSpacing(4)
        note_row.addStretch(1)
        self.note_labels = []
        for _ in range(9):
            note = QLabel("♪", self)
            note.setAlignment(Qt.AlignCenter)
            note.setStyleSheet(
                "color: #888888; background-color: transparent; font-size: 12px;"
            )
            self.note_labels.append(note)
            note_row.addWidget(note)
        note_row.addStretch(1)
        bond_layout.addLayout(note_row)

        self.bond_label = BodyLabel("特殊台词解锁", self)
        self.bond_label.setAlignment(Qt.AlignCenter)
        self.bond_label.setStyleSheet(
            "color: #ffffff; background-color: transparent; font-size: 10px;"
        )
        bond_layout.addWidget(self.bond_label)
        header.addLayout(bond_layout)
        root.addLayout(header)

        # 每行布局：名称（等宽） | 进度条（拉伸） | 数值（等宽，位于条右侧）
        # 名称列与数值列统一宽度，保证四根条长度一致。
        self.bars = {}
        self.value_labels = {}
        row_labels = []
        row_values = []
        for key, label in (
            ("stamina", "行动力"),
            ("satiety", "饱腹度"),
            ("friendship", "友情点"),
            ("exp", "经验值"),
        ):
            row = QHBoxLayout()
            row.setSpacing(6)
            lbl = BodyLabel("{}：".format(label), self)
            lbl.setStyleSheet("color: #ffffff; background-color: transparent;")
            row.addWidget(lbl)
            row_labels.append(lbl)
            bar = RoundedProgressBar(self)
            self.bars[key] = bar
            row.addWidget(bar, 1)
            val = BodyLabel(self)
            val.setStyleSheet("color: #ffffff; background-color: transparent;")
            val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.value_labels[key] = val
            row.addWidget(val)
            row_values.append(val)
            root.addLayout(row)

        name_w = max(l.sizeHint().width() for l in row_labels)
        for l in row_labels:
            l.setFixedWidth(name_w)
        # 数值列按最宽内容预留：友情满级显示 "333/333"
        val_w = row_values[0].fontMetrics().horizontalAdvance("333/333") + 8
        for v in row_values:
            v.setFixedWidth(val_w)

        # 面板宽度 = 边距 + 名称列 + 间距 + 进度条最小宽度 + 间距 + 数值列
        panel_w = 14 + 14 + name_w + 6 + 60 + 6 + val_w
        self.setFixedWidth(max(260, panel_w))
        self.hide()

    def refresh(self, data):
        """data: dict 由 RaiseSystem.get_panel_data() 提供。"""
        self.level_label.setText("等级：Lv.{}".format(data["level"]))
        for key, max_key in (
            ("stamina", "max_stamina"),
            ("satiety", "max_satiety"),
            ("friendship", "max_friendship"),
            ("exp", "exp_to_next"),
        ):
            if key == "exp":
                if data["level"] >= 333:
                    self.bars[key].setValue(100)
                    self.value_labels[key].setText("max")
                    continue
                # 经验条显示：当前等级内已获得经验 / 当前等级升级所需经验
                current = data["exp"]
                next_exp = self._next_exp(data["level"])
                if data["level"] <= 0:
                    level_threshold = 0.0
                else:
                    level_threshold = self._next_exp(data["level"] - 1)
                in_level = max(0.0, current - level_threshold)
                level_up_need = max(1.0, next_exp - level_threshold)
                pct = min(100, int(in_level / level_up_need * 100))
                self.bars[key].setValue(pct)
                self.value_labels[key].setText(
                    "{}/{}".format(round(in_level), round(level_up_need))
                )
            else:
                current = data[key]
                maximum = data[max_key]
                pct = min(100, int(current / maximum * 100)) if maximum > 0 else 0
                self.bars[key].setValue(pct)
                # 取整方式统一为 round，与经验值一致
                self.value_labels[key].setText(
                    "{}/{}".format(round(current), round(maximum))
                )
        # 更新音符颜色与说明文字
        unlocked = data.get("unlocked_count", 0)
        for i, note in enumerate(self.note_labels):
            color = "#ffffff" if i < unlocked else "#888888"
            note.setStyleSheet(
                "color: {}; background-color: transparent; font-size: 12px;".format(color)
            )
        self.bond_label.setText("特殊台词解锁")

        self.adjustSize()
        self._place_near_pet()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        color = QColor(RAISE_PANEL_COLOR)
        color.setAlpha(168)
        painter.setBrush(color)
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(self.rect(), 16, 16)
        super().paintEvent(event)

    @staticmethod
    def _next_exp(level):
        """估算下一级所需经验（sin 曲线 round 阈值反推）。"""
        if level >= 333:
            return 0
        import math

        from . import constants as cst

        # round(333 * sin(exp / MAX * π / 2)) == level + 1
        # 阈值取 333 * sin(...) >= level + 0.5
        ratio = (level + 0.5) / 333.0
        # ratio 在 level=332 时略小于 1，asin 仍有限
        return cst.RAISE_MAX_EXP * (2.0 / math.pi) * math.asin(ratio)

    def _place_near_pet(self):
        if not self._pet or not self._pet.isVisible():
            return
        from PySide6.QtGui import QGuiApplication
        screen = QGuiApplication.screenAt(self._pet.frameGeometry().center())
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        avail = screen.availableGeometry()
        geo = self._pet.frameGeometry()
        gap = 10
        # 面板只放桌宠左侧或右侧：优先右侧，空间不足则放左侧
        x = geo.right() + gap
        if x + self.width() > avail.right():
            x = geo.left() - self.width() - gap
        x = max(avail.left(), min(x, avail.right() - self.width()))
        # 垂直方向与桌宠居中对齐，并钳制在屏幕工作区内
        y = geo.center().y() - self.height() // 2
        y = max(avail.top(), min(y, avail.bottom() - self.height()))
        self.move(x, y)

    def show(self):
        self._place_near_pet()
        super().show()
        self.raise_()


# ---------------------------------------------------------------------------
# 答谢食物掉落动画：小图片从较低位置受重力落到桌宠底部，带小幅旋转。
# ---------------------------------------------------------------------------
class FoodFallWidget(QWidget):
    """显示一张食物图片从较低位置掉落，最终落在桌宠本体底部。"""

    # 掉落物理参数：重力加速度（px/s²）、反弹能量保留比、停稳速度阈值（px/s）
    _GRAVITY = 520.0
    _BOUNCE = 0.42
    _SETTLE_V = 40.0

    def __init__(self, pet, pic_path, on_top=True):
        super().__init__(None)
        self._pet = pet
        flags = Qt.FramelessWindowHint | Qt.Tool | Qt.NoDropShadowWindowHint
        if on_top:
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

        self._pix = QPixmap(resource_path(pic_path))
        if self._pix.isNull():
            self._img_w = self._img_h = 0
            self.resize(1, 1)
            self.deleteLater()
            return
        self._pix = self._pix.scaled(40, 40, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self._img_w = self._pix.width()
        self._img_h = self._pix.height()
        # 额外留白，防止旋转时图片四角被截断
        self._pad = 12
        self.resize(self._img_w + 2 * self._pad, self._img_h + 2 * self._pad)

        self._cx, self._floor_cy, start_cy = self._calc_positions()
        self._cy = float(start_cy)
        self._vy = 0.0
        self._angle = random.uniform(-10.0, 10.0)
        self._v_angle = random.choice([-1, 1]) * random.uniform(35.0, 65.0)

        self._place(self._cx, self._cy)
        self.show()
        self.raise_()

        self._timer = QTimer(self, interval=16)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _calc_positions(self):
        from PySide6.QtGui import QGuiApplication

        screen = (
            QGuiApplication.screenAt(self._pet.frameGeometry().center())
            if (self._pet and self._pet.isVisible())
            else QGuiApplication.primaryScreen()
        )
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        avail = screen.availableGeometry()
        if self._pet and self._pet.isVisible():
            geo = self._pet.frameGeometry()
            x = geo.center().x()
            # 落点：食物底部对齐桌宠底部
            floor_cy = geo.bottom() - self._img_h / 2.0
            # 起始位置：仅比桌宠顶部高出一点，已大幅降低
            start_cy = max(
                avail.top() + self._img_h / 2.0 + self._pad + 10,
                geo.top() - 80 + self._img_h / 2.0,
            )
        else:
            x = avail.center().x()
            floor_cy = avail.center().y()
            start_cy = max(
                avail.top() + self._img_h / 2.0 + self._pad + 10,
                avail.center().y() - 150,
            )
        return x, floor_cy, start_cy

    def _tick(self):
        dt = self._timer.interval() / 1000.0
        self._vy += self._GRAVITY * dt
        self._cy += self._vy * dt
        self._angle += self._v_angle * dt
        if self._cy >= self._floor_cy:
            self._cy = float(self._floor_cy)
            if self._vy < self._SETTLE_V:
                self._place(self._cx, self._floor_cy)
                self.deleteLater()
                return
            self._vy = -self._vy * self._BOUNCE
            # 反弹后翻转并削弱旋转，更自然
            self._v_angle *= -0.7
        self._place(self._cx, self._cy)

    def _place(self, cx, cy):
        x = int(cx - self._img_w / 2.0 - self._pad)
        y = int(cy - self._img_h / 2.0 - self._pad)
        self.move(x, y)
        self.update()

    def paintEvent(self, event):
        if self._pix.isNull():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.setRenderHint(QPainter.Antialiasing)
        # 以图片中心为轴旋转
        painter.translate(self._pad + self._img_w / 2.0, self._pad + self._img_h / 2.0)
        painter.rotate(self._angle)
        painter.drawPixmap(-self._img_w / 2.0, -self._img_h / 2.0, self._pix)
        painter.end()


# ---------------------------------------------------------------------------
# 通关庆贺：已通关标志 False -> True 时，全屏渐显 assets/恭喜通关.png。
# 柔和的浅蓝半透明底衬（与贺图配色一致），渐显 -> 停留 -> 渐隐，
# 仅 Esc 可提前关闭，避免突兀。
# ---------------------------------------------------------------------------
class ClearCelebrationWidget(QWidget):
    """全屏展示通关贺图：渐显 0.8s，停留 6s，渐隐 0.8s 后自动关闭。"""

    _FADE_MS = 800
    _HOLD_MS = 6000

    def __init__(self, pet, on_top=True):
        super().__init__(None)
        self._pet = pet
        flags = Qt.FramelessWindowHint | Qt.Tool
        if on_top:
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self._closing = False

        self._pix = QPixmap(resource_path(os.path.join("assets", "恭喜通关.png")))

        # 覆盖桌宠所在屏幕的整个屏幕（含任务栏区域）
        from PySide6.QtGui import QGuiApplication

        screen = None
        if pet is not None:
            screen = QGuiApplication.screenAt(pet.frameGeometry().center())
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        self.setGeometry(screen.geometry())

        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()

        # 渐显
        self._fade_in = self._make_fade(1.0)
        self._fade_in.start()
        # 停留结束后渐隐关闭
        QTimer.singleShot(self._FADE_MS + self._HOLD_MS, self._dismiss)

    def _make_fade(self, end_opacity):
        anim = QPropertyAnimation(self, b"windowOpacity", self)
        anim.setDuration(self._FADE_MS)
        anim.setStartValue(self.windowOpacity())
        anim.setEndValue(end_opacity)
        anim.setEasingCurve(QEasingCurve.Type.InOutQuad)
        return anim

    def _dismiss(self):
        if self._closing:
            return
        self._closing = True
        self._fade_out = self._make_fade(0.0)
        self._fade_out.finished.connect(self.close)
        self._fade_out.start()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self._dismiss()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        # 与贺图同色系（浅蓝）的柔和底衬，略带透明
        painter.fillRect(self.rect(), QColor(219, 233, 248, 205))
        if not self._pix.isNull():
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            scaled = self._pix.scaled(
                int(self.width() * 0.86),
                int(self.height() * 0.86),
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
            x = (self.width() - scaled.width()) // 2
            y = (self.height() - scaled.height()) // 2
            painter.drawPixmap(x, y, scaled)
        painter.end()


# 避免空行导致文件解析异常
