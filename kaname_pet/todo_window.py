# -*- coding: utf-8 -*-
"""记忆 / 待办清单窗口（便签条样式）。"""

from collections import deque
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import (
    FluentIcon,
    MessageBox,
    PushButton,
    SmoothScrollArea,
    StrongBodyLabel,
    TransparentToolButton,
)

from .constants import (
    DIALOG_AUTOCLOSE_MS,
    NOTE_COLORS,
)
from .ui_common import DeadlineDialog, _apply_material
from .utils import _darker_color, parse_deadline

class NoteContainer(QWidget):
    """承载便签的容器。"""

    def __init__(self, todo_window, parent=None):
        super().__init__(parent)
        self.todo_window = todo_window


class NoteFrame(QFrame):
    """单条记忆便签：支持右键复制、左键拖拽排序。"""

    def __init__(self, mem, todo_window, parent=None):
        super().__init__(parent)
        self.mem = mem
        self.todo_window = todo_window
        self.setMouseTracking(True)
        self._drag_start = None
        self._drag_offset = None
        self._dragging = False
        self._build_ui()

    def _build_ui(self):
        color = self.mem.get("color") or NOTE_COLORS[0]
        self.setStyleSheet(
            "QFrame {"
            " background-color: %s;"
            " border: none;"
            " border-radius: 10px;"
            " }"
            "QFrame:hover { background-color: %s; }" % (color, color)
        )
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 8, 10, 8)
        v.setSpacing(4)

        text_label = QLabel(self.mem.get("text", ""), self)
        text_label.setTextFormat(Qt.PlainText)
        text_label.setWordWrap(True)
        text_label.setStyleSheet(
            "color: %s; background-color: transparent;" % _darker_color(color)
        )
        font = text_label.font()
        font.setPointSize(10)
        if self.mem.get("done"):
            font.setStrikeOut(True)
        text_label.setFont(font)
        v.addWidget(text_label)

        meta = [self.mem.get("ts", "")]
        if self.mem.get("is_task"):
            meta.append("已完成" if self.mem.get("done") else "任务")
            if self.mem.get("deadline"):
                meta.append("截止 " + self.mem["deadline"])
        meta_label = QLabel(" · ".join(p for p in meta if p), self)
        meta_label.setStyleSheet("color: rgba(0, 0, 0, 120); font-size: 11px;")
        v.addWidget(meta_label)

        btns = QHBoxLayout()
        btns.setSpacing(6)
        if not self.mem.get("is_task"):
            btn_task = PushButton(FluentIcon.FLAG, "转为任务", self)
            btn_task.clicked.connect(lambda _=False: self.todo_window._convert_to_task(self.mem))
            btns.addWidget(btn_task)
        elif not self.mem.get("done"):
            btn_done = PushButton(FluentIcon.ACCEPT, "完成任务", self)
            btn_done.clicked.connect(lambda _=False: self.todo_window._complete_task(self.mem))
            btns.addWidget(btn_done)
            btn_ddl = TransparentToolButton(FluentIcon.DATE_TIME, self)
            btn_ddl.setToolTip("修改截止日期")
            btn_ddl.clicked.connect(lambda _=False: self.todo_window._edit_deadline(self.mem))
            btns.addWidget(btn_ddl)
        else:
            btn_reopen = PushButton(FluentIcon.RETURN, "恢复任务", self)
            btn_reopen.clicked.connect(lambda _=False: self.todo_window._reopen_task(self.mem))
            btns.addWidget(btn_reopen)
        btns.addStretch(1)
        btn_del = TransparentToolButton(FluentIcon.DELETE, self)
        btn_del.setToolTip("删除")
        btn_del.clicked.connect(lambda _=False: self.todo_window._delete(self.mem))
        btns.addWidget(btn_del)
        v.addLayout(btns)

    def _is_on_button(self, pos):
        child = self.childAt(pos)
        while child is not None:
            if isinstance(child, (PushButton, TransparentToolButton)):
                return True
            child = child.parentWidget()
        return False

    def contextMenuEvent(self, event):
        text = self.mem.get("text", "")
        if text:
            QGuiApplication.clipboard().setText(text)
            self.todo_window.show_copy_feedback()
        event.accept()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and not self._is_on_button(event.position().toPoint()):
            self._drag_start = event.position().toPoint()
            self._drag_offset = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if not (event.buttons() & Qt.LeftButton) or self._drag_start is None:
            super().mouseMoveEvent(event)
            return
        if (event.position().toPoint() - self._drag_start).manhattanLength() < 8:
            super().mouseMoveEvent(event)
            return
        if not self._dragging:
            self._dragging = True
            self.grabMouse()
            self.setCursor(Qt.ClosedHandCursor)
            self.todo_window._show_ghost(self, event.globalPosition().toPoint())
        self.todo_window._move_ghost(event.globalPosition().toPoint())
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self._dragging:
                self._dragging = False
                self.releaseMouse()
                self.unsetCursor()
                global_pos = event.globalPosition().toPoint()
                container_pos = self.todo_window.container.mapFromGlobal(global_pos)
                new_idx = self.todo_window._visual_index_at_y(container_pos.y(), exclude_mem=self.mem)
                self.todo_window._reorder_mem(self.mem, new_idx)
                self.todo_window._hide_ghost()
                self._drag_start = None
                self._drag_offset = None
                event.accept()
                return
            self._drag_start = None
            self._drag_offset = None
        super().mouseReleaseEvent(event)


class TodoWindow(QWidget):
    def __init__(self, pet):
        super().__init__(None)
        self.pet = pet
        self.setWindowTitle("雲储存")
        self.resize(430, 580)
        if not pet.windowIcon().isNull():
            self.setWindowIcon(pet.windowIcon())

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)

        header = QHBoxLayout()
        self.summary_label = StrongBodyLabel(self)
        header.addWidget(self.summary_label, 1)
        clear_btn = PushButton(FluentIcon.DELETE, "清空记忆", self)
        clear_btn.clicked.connect(self._clear_memories)
        header.addWidget(clear_btn)
        ddl_btn = PushButton(FluentIcon.CALENDAR, "    DDL一览", self)
        ddl_btn.setStyleSheet(
            "QPushButton { background-color: #96B5DD; color: #000000; border: none; border-radius: 5px; padding: 5px 20px; }"
        )
        ddl_btn.clicked.connect(self._show_ddl_overview)
        header.addWidget(ddl_btn)
        root.addLayout(header)

        self.scroll = SmoothScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.container = NoteContainer(self)
        self.notes_layout = QVBoxLayout(self.container)
        self.notes_layout.setContentsMargins(2, 2, 2, 2)
        self.notes_layout.setSpacing(8)
        self.notes_layout.addStretch(1)
        self.scroll.setWidget(self.container)
        root.addWidget(self.scroll, 1)

        self.refresh()
        self._drag_ghost = QLabel(None)
        self._drag_ghost.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool)
        self._drag_ghost.setAttribute(Qt.WA_TranslucentBackground)
        self._drag_ghost.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._drag_ghost.setWindowOpacity(0.75)
        self._drag_ghost.hide()
        self.setStyleSheet("QWidget { background-color: #FAFAFA; }")
        _apply_material(self)

    def hideEvent(self, event):
        self._hide_ghost()
        super().hideEvent(event)

    def keyPressEvent(self, event):
        # Esc 关闭当前窗口
        if event.key() == Qt.Key_Escape:
            self.close()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event):
        self._hide_ghost()
        super().closeEvent(event)

    def _display_items(self):
        """展示顺序：最新一条排在最前。"""
        return list(reversed(list(self.pet.memories)))

    def _show_ghost(self, note, global_pos):
        """显示拖拽便签的半透明浮层。"""
        self._ghost_offset = note._drag_offset
        pixmap = note.grab()
        self._drag_ghost.setPixmap(pixmap)
        self._drag_ghost.resize(pixmap.size())
        self._drag_ghost.move(global_pos - self._ghost_offset)
        self._drag_ghost.show()
        self._drag_ghost.raise_()

    def _move_ghost(self, global_pos):
        """让拖拽浮层跟随鼠标。"""
        if self._drag_ghost.isVisible():
            self._drag_ghost.move(global_pos - self._ghost_offset)

    def _hide_ghost(self):
        """隐藏并清理拖拽浮层。"""
        self._drag_ghost.hide()
        self._drag_ghost.clear()

    def _reorder_mem(self, mem, visual_idx):
        """将记忆 mem 调整到视觉索引 visual_idx（0 为最新一条）。"""
        display = self._display_items()
        old_idx = None
        for i, m in enumerate(display):
            if m is mem:
                old_idx = i
                break
        if old_idx is None or old_idx == visual_idx:
            return
        display.pop(old_idx)
        if visual_idx > old_idx:
            visual_idx -= 1
        display.insert(visual_idx, mem)
        self.pet.memories = deque(reversed(display), maxlen=333)
        self.pet.memories_changed()

    def _show_ddl_overview(self):
        tasks = [
            m for m in self.pet.memories
            if m.get("is_task") and not m.get("done") and m.get("deadline")
        ]
        if not tasks:
            box = MessageBox("DDL 一览", "还没有设置截止日期的任务。", self)
            box.hideCancelButton()
            QTimer.singleShot(DIALOG_AUTOCLOSE_MS, box.reject)
            box.exec()
            return
        now = datetime.now()
        today = now.date()
        lines = []
        for m in sorted(
            tasks, key=lambda x: parse_deadline(x["deadline"]) or datetime.max
        ):
            dt = parse_deadline(m["deadline"])
            if dt is None:
                suffix = "日期无法解析"
            elif dt <= now:
                overdue_days = (today - dt.date()).days
                suffix = (
                    "已过期 {} 天".format(overdue_days)
                    if overdue_days > 0 else "已过期"
                )
            elif dt.date() == today:
                suffix = "今天截止！"
            else:
                suffix = "剩 {} 天".format((dt.date() - today).days)
            lines.append("{} · {} · {}".format(m["deadline"], m["text"], suffix))
        box = MessageBox(
            "DDL 一览",
            "未完成任务的截止日期（按时间排序）：\n\n" + "\n".join(lines),
            self,
        )
        box.hideCancelButton()
        QTimer.singleShot(DIALOG_AUTOCLOSE_MS, box.reject)
        box.exec()

    def _visual_index_at_y(self, y, exclude_mem=None):
        """根据 y 坐标找到 notes_layout 中对应的视觉索引。"""
        for i in range(self.notes_layout.count() - 1):
            w = self.notes_layout.itemAt(i).widget()
            if w is None:
                continue
            if exclude_mem is not None and getattr(w, "mem", None) is exclude_mem:
                continue
            geo = w.geometry()
            if y < geo.center().y():
                return i
        return self.notes_layout.count() - 1

    def refresh(self):
        while self.notes_layout.count() > 1:
            item = self.notes_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        memories = list(self.pet.memories)
        tasks = [m for m in memories if m.get("is_task")]
        undone = [m for m in tasks if not m.get("done")]
        self.summary_label.setText(
            "共 {} 条记忆 · 任务 {} 项（未完成 {}）".format(
                len(memories), len(tasks), len(undone)
            )
        )

        items = self._display_items()
        if not items:
            empty = QLabel("现在还没有任何记忆。", self.container)
            empty.setAlignment(Qt.AlignCenter)
            self.notes_layout.insertWidget(0, empty)
            return
        for pos, mem in enumerate(items):
            note = NoteFrame(mem, self, self.container)
            self.notes_layout.insertWidget(pos, note)

    def show_copy_feedback(self):
        """在雲储存窗口底部居中显示已复制反馈，约 3.33 秒后自动消失。"""
        if not hasattr(self, "_copy_feedback"):
            self._copy_feedback = QLabel("✔️已复制", self)
            self._copy_feedback.setStyleSheet(
                "QLabel { color: #96B5DD; background-color: rgba(255,255,255,220); "
                "border-radius: 8px; padding: 5px 12px; font-size: 12px; }"
            )
            self._copy_feedback.adjustSize()
        self._copy_feedback.move(
            (self.width() - self._copy_feedback.width()) // 2,
            self.height() - self._copy_feedback.height() - 25,
        )
        self._copy_feedback.show()
        self._copy_feedback.raise_()
        QTimer.singleShot(3330, self._copy_feedback.hide)

    def _clear_memories(self):
        self.pet._clear_memory(parent=self)

    def _convert_to_task(self, mem):
        dlg = DeadlineDialog(self, current=mem.get("deadline"))
        if dlg.exec_() != QDialog.Accepted:
            return
        mem["deadline"] = dlg.deadline()
        mem["is_task"] = True
        mem["done"] = False
        self.pet.memories_changed()
        # 与“设置提醒”成功一致的庆祝：吐舌动画 + 答谢食物掉落 + 气泡台词
        self.pet._play_action("tongue")
        if self.pet.raise_system.is_enabled():
            changes = self.pet.raise_system.food_reward()
            if changes:
                self.pet._show_floating_text(changes)
                if self.pet._raise_panel.isVisible():
                    self.pet._raise_panel.refresh(self.pet.raise_system.get_panel_data())

    def _edit_deadline(self, mem):
        dlg = DeadlineDialog(self, current=mem.get("deadline"))
        if dlg.exec_() != QDialog.Accepted:
            return
        mem["deadline"] = dlg.deadline()
        self.pet.memories_changed()

    def _complete_task(self, mem):
        mem["done"] = True
        self.pet.memories_changed()
        self.pet.play_celebration()
        # 设置中开启“自动清理已完成任务”时：3.33 秒后自动移出列表；
        # 期间点击“恢复任务”作废旧结论，则本次不移除
        if self.pet.settings.get("auto_clear_done", False):
            QTimer.singleShot(3330, lambda m=mem: self._auto_remove_completed(m))

    def _auto_remove_completed(self, mem):
        """自动清理：任务仍为已完成且仍在列表中时才移除。"""
        if not mem.get("done"):
            return
        if not any(m is mem for m in self.pet.memories):
            return
        self.pet.delete_memory(mem)

    def _reopen_task(self, mem):
        mem["done"] = False
        self.pet.memories_changed()

    def _delete(self, mem):
        self.pet.delete_memory(mem)

    def _move(self, mem, up):
        self.pet.move_memory(mem, up)


