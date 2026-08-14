# -*- coding: utf-8 -*-
"""桌宠主窗口：状态机、交互、记忆、设置入口与浮层管理。"""

import json
import os
import random
import re
import sys
import time
import traceback
from collections import deque
from datetime import datetime

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import (
    QGuiApplication,
    QIcon,
    QPainter,
    QPen,
    QPixmap,
    QRegion,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QLabel,
    QWidget,
)

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
except ImportError:
    QAudioOutput = None
    QMediaPlayer = None
from qfluentwidgets import (
    Action,
    FluentIcon,
    MessageBox,
    RoundMenu,
)

from .bilibili import AlertDialog
from . import constants as cst
from .constants import (
    ACTION,
    ACTION_GIFS,
    ACTION_LINES,
    APP_NAME,
    BILIBILI_DYNAMIC_URL,
    BILIBILI_LIVE_URL,
    BUBBLE_SHOW_MS,
    CLICK_REACTION_RESET_MS,
    CLICK_REACTIONS,
    CLICK_WINDOW_MS,
    CLOCK_CHECK_MS,
    COUNTDOWN_TICK_MS,
    DIALOG_AUTOCLOSE_MS,
    DDL_REMIND_S,
    DISPLAY_SCALE,
    DRAG,
    DRAG_THRESHOLD,
    EDGE_TOLERANCE,
    HOVER_COOLDOWN_S,
    HOVER_TRIGGER_MS,
    IDLE_DAY,
    IDLE_NIGHT,
    IDLE_TIMEOUT_RANDOM,
    NOTE_COLORS,
    RARE,
    RARE_LINES,
    RARE_POOL,
    TASK_REMINDERS,
    WALL,
    WALL_EDGES,
)
from .gif_player import GifPlayer
from .raise_system import RaiseSystem
from .settings_window import SettingsWindow
from .todo_window import TodoWindow
from .ui_common import (
    BubbleWidget,
    ClearCelebrationWidget,
    CountdownWidget,
    FloatingTextWidget,
    FoodFallWidget,
    MemoryDialog,
    RaisePanel,
    ReminderDialog,
)
from .utils import (
    _log_error,
    desktop_path,
    is_night,
    load_settings,
    open_netease_playlist,
    parse_deadline,
    resource_path,
    save_settings,
    set_auto_start,
    set_win_topmost,
    trigger_screenshot,
)

try:
    from send2trash import send2trash
except ImportError:  # 兜底：缺少依赖时投喂仅播放动画
    send2trash = None

# ---------------------------------------------------------------------------
# 桌宠主窗口
# ---------------------------------------------------------------------------
class PetWindow(QWidget):
    f5_pressed = Signal()

    def __init__(self):
        super().__init__()
        self.settings = load_settings()
        self.setWindowFlags(self._calc_window_flags())
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        self.setWindowTitle(APP_NAME)

        self.label = QLabel(self)

        self.state = None
        self.player = None
        self.tray = None  # main() 中注入，用于倒计时气泡通知
        self.memories = deque(maxlen=333)
        self._load_memories()

        self._drag_offset = None
        self._press_pos = None
        self._dragged = False
        self._pending_shout = False
        self._suppress_click = False  # 双击后忽略紧随的第二次松手，避免多计一次互动
        self._wall_edge = None        # 当前停靠的边缘（WALL 状态下有效）
        self._ctrl_click_pressed = False     # Ctrl+左键按下标志，用于打开网易云歌单

        # 10 秒时间窗口内的连击互动计数（1 摸头 / 2 变态 / 3 慌 / 4+ 生气）；
        # 处于反应状态中时窗口缩短为 5 秒（见 _play_click_reaction）
        self._click_count = 0
        self._interaction_timer = QTimer(self)
        self._interaction_timer.setSingleShot(True)
        self._interaction_timer.timeout.connect(self._reset_click_count)

        # 单击延迟判定（区分单击/双击）
        self._click_timer = QTimer(self)
        self._click_timer.setSingleShot(True)
        self._click_timer.timeout.connect(self._on_single_click)

        # 悬停互动：停留 2 秒后等概率触发“贴贴”或“我喜欢你”
        self._hover_stick_timer = QTimer(self)
        self._hover_stick_timer.setSingleShot(True)
        self._hover_stick_timer.timeout.connect(self._on_hover_stick)
        self._last_hover_trigger = 0.0

        # 空闲计时器：1 分钟无交互则掷稀有动画
        self._idle_timer = QTimer(self)
        self._idle_timer.setSingleShot(True)
        self._idle_timer.timeout.connect(self._on_idle_timeout)

        # 昼夜切换检查
        self._clock_timer = QTimer(self)
        self._clock_timer.timeout.connect(self._check_time)
        self._clock_timer.start(CLOCK_CHECK_MS)

        # 倒计时提醒：前台可视，每秒刷新一次
        self._countdown_timer = QTimer(self)
        self._countdown_timer.timeout.connect(self._countdown_tick)
        self._countdown_end = None

        # 气泡 / 倒计时浮层与待办窗口（跟随“始终置顶”设置）
        on_top = self.settings.get("always_on_top", True)
        self._bubble = BubbleWidget(self, on_top=on_top)
        self._bubble.hidden.connect(self._drain_priority_bubble_queue)
        self._priority_bubble_queue = []
        self._countdown_widget = CountdownWidget(self, on_top=on_top)
        self._todo = None
        self._cloud_tape = None
        self._settings_window = None
        self._last_ddl_remind = None
        self._alert_dialog = None

        # 养成系统
        self.raise_system = RaiseSystem(self)
        self._raise_panel = RaisePanel(self, on_top=on_top)
        self._raise_panel.setVisible(False)
        self.raise_system.values_changed.connect(self._on_raise_values_changed)
        self.raise_system.friendship_milestone.connect(self._on_raise_milestone)
        self.raise_system.food_falling.connect(self._on_food_falling)
        self.raise_system.game_cleared.connect(self._on_game_cleared)
        self._clear_celebration = None  # 通关庆贺全屏浮层
        self._active_floats = []  # 保持数值浮层/答谢食物的 Python 引用
        self._last_float_time = 0.0
        self._float_burst_index = 0

        # B站动态/直播提醒：由 main() 注入并启动后台线程
        self._monitor = None

        self.f5_pressed.connect(lambda: self._play_action("clean"))

        self._enter_idle()

    def set_monitor(self, monitor):
        """注入 BilibiliMonitor 并连接提醒信号。"""
        self._monitor = monitor
        monitor.new_dynamic.connect(self._on_new_dynamic)
        monitor.live_started.connect(self._on_live_started)
        monitor.want_play.connect(lambda: self._play_action("want"))

    def reset_bilibili_client(self):
        """B站查询技术路线切换后，让监控线程下次检查时重建客户端。"""
        if self._monitor is not None:
            self._monitor.reset_client()

    def _on_new_dynamic(self, text, link):
        """新动态提醒：显示对话框。want 统一由 want_play 信号驱动。"""
        self._show_alert("kaname有新的动态哦～", "『{}』".format(text), link or BILIBILI_DYNAMIC_URL)

    def _on_live_started(self):
        """开播提醒：显示对话框。want 统一由 want_play 信号驱动。"""
        self._show_alert("要开播！", "要开播啦！", BILIBILI_LIVE_URL)

    def _show_alert(self, title, body, link):
        """显示优先级最高的提醒对话框；已有对话框则先关闭。"""
        if self._alert_dialog is not None:
            self._alert_dialog.close()
            self._alert_dialog.deleteLater()
        dlg = AlertDialog(title, body, link, self)
        self._alert_dialog = dlg
        dlg.finished.connect(lambda: setattr(self, "_alert_dialog", None))
        self._place_alert(dlg)
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _place_alert(self, dlg):
        """将提醒对话框居中到桌宠所在屏幕。"""
        screen = QGuiApplication.screenAt(self.frameGeometry().center())
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        geo = screen.availableGeometry()
        dlg.adjustSize()
        dlg.move(
            geo.center().x() - dlg.width() // 2,
            geo.center().y() - dlg.height() // 2,
        )

    def _play_want(self):
        """鼠标中键触发：播放 want 并立即检查一次动态。"""
        if self._monitor is not None:
            self._monitor.manual_check_dynamic()
        self._play_action("want")
        if self.raise_system.is_enabled():
            changes = self.raise_system.apply_interaction("bilibili_manual")
            if changes:
                self._show_floating_text(changes)
                if self._raise_panel.isVisible():
                    self._raise_panel.refresh(self.raise_system.get_panel_data())

    # ------------------------------------------------------------- 状态机
    def _enter_idle(self):
        self.state = IDLE_NIGHT if is_night() else IDLE_DAY
        key = "idle_night" if self.state == IDLE_NIGHT else "idle_day"
        self._play(ACTION_GIFS[key], loops=0)
        self._idle_timer.start(random.randint(*IDLE_TIMEOUT_RANDOM) * 1000)
        self._maybe_remind_ddl()

    def _play_action(self, key, mirrored=False, state=ACTION):
        self.state = state
        self._play(ACTION_GIFS[key], loops=3, mirrored=mirrored)
        # 养成系统：根据动作键自动结算互动数值
        if self.raise_system.is_enabled() and key in cst.INTERACTION_REWARDS:
            if key == "menu_drink":
                # 奶茶走每日计数器：满 12 杯后动画照常但无收益
                changes = self.raise_system.apply_milk_drink()
            else:
                low_immune = cst.INTERACTION_REWARDS[key].get("low_stamina_immune", False)
                changes = self.raise_system.apply_interaction(key, low_stamina_immune=low_immune)
            if changes:
                self._show_floating_text(changes)
                if self._raise_panel.isVisible():
                    self._raise_panel.refresh(self.raise_system.get_panel_data())
        self._show_action_line(key)

    def _show_floating_text(self, changes):
        """在桌宠上短暂浮现数值变化。"""
        if not changes:
            return
        now = time.time()
        # 0.8 秒内连续出现视为同一 burst，向上错开；超过则复位到初始位置
        if now - self._last_float_time > 0.8:
            self._float_burst_index = 0
        else:
            self._float_burst_index += 1
        self._last_float_time = now
        widget = FloatingTextWidget(
            self, changes,
            on_top=self.settings.get("always_on_top", True),
            stack_index=self._float_burst_index,
        )
        self._active_floats.append(widget)
        widget.destroyed.connect(lambda obj=widget: self._purge_float(obj))
        widget.show()

    def _purge_float(self, widget):
        if widget in self._active_floats:
            self._active_floats.remove(widget)

    def _show_action_line(self, key):
        """触发动作时显示一句要口吻的台词（有配文案的动作才有）。"""
        # 若当前正在显示任务提醒/DDL 等优先气泡，或新动态/开播提醒对话框
        if self._alert_dialog is not None and self._alert_dialog.isVisible():
            return
        if self._bubble.isVisible() and self._bubble.is_priority:
            return
        lines = ACTION_LINES.get(key)
        if lines is None:
            lines = RARE_LINES.get(key)
        if not lines:
            return

        # 养成系统开启时，低饱腹概率替换为临时提示文案；
        # 低体力文案仅在该次互动完全无收益（体力不足以结算）时概率播放
        if self.raise_system.is_enabled() and key not in ("shout", "want"):
            if self.raise_system.is_hungry() and random.random() < 0.5:
                self._bubble.show_text(self.raise_system.format_line(
                    self.raise_system.random_hungry_line()))
                return
            reward_key = key if key in cst.INTERACTION_REWARDS else "rare_idle"
            if (self.raise_system.stamina_insufficient_for(reward_key)
                    and random.random() < 0.5):
                self._bubble.show_text(self.raise_system.format_line(
                    self.raise_system.random_tired_line()))
                return
            # 已解锁友情台阶台词随机复现（20% 概率替换动作文案）
            if random.random() < 0.2:
                line = self.raise_system.random_unlocked_friendship_line()
                if line:
                    self._bubble.show_text(line)
                    return

        if lines and self.isVisible():
            self._bubble.show_text(random.choice(lines))

    def play_celebration(self):
        """完成任务等值得庆祝的时刻：播放“点赞.gif”。"""
        self._play_action("praise")
        if self.raise_system.is_enabled():
            changes = self.raise_system.apply_interaction("complete_task")
            if changes:
                self._show_floating_text(changes)
                if self._raise_panel.isVisible():
                    self._raise_panel.refresh(self.raise_system.get_panel_data())

    def _play(self, rel_path, loops, mirrored=False, flipped=False, pingpong=False):
        self._idle_timer.stop()
        if self.player is not None:
            self.player.stop()
            try:
                self.player.finished.disconnect()
            except (TypeError, RuntimeError):
                pass
            self.player.deleteLater()
        player = GifPlayer(
            resource_path(os.path.join("assets", rel_path)),
            mirrored=mirrored,
            flipped=flipped,
            scale=DISPLAY_SCALE,
            parent=self,
            pingpong=pingpong,
        )
        if player.is_empty:
            player.deleteLater()
            return
        self.player = player
        player.frame_ready.connect(self.label.setPixmap)
        player.finished.connect(self._on_action_finished)
        size = player.frame_size
        self.resize(size)
        self.label.resize(size)
        player.play(loops)

    def _on_action_finished(self):
        # 倒计时在动画播放期间归零：补播“大叫.gif”
        if self._pending_shout:
            self._pending_shout = False
            self._play_action("shout")
            return
        # 互动动作播完时若仍贴在屏幕边缘，恢复贴边停靠，否则回待机
        self._check_edges(hover_resume=True)

    def _on_idle_timeout(self):
        roll = random.random()
        for rel_path, threshold in RARE_POOL:
            if roll > threshold:
                self.state = RARE
                self._play(rel_path, loops=3)
                self._show_action_line(rel_path)
                if self.raise_system.is_enabled():
                    changes = self.raise_system.apply_interaction(
                        "rare_idle", low_stamina_immune=True
                    )
                    if changes:
                        self._show_floating_text(changes)
                        if self._raise_panel.isVisible():
                            self._raise_panel.refresh(self.raise_system.get_panel_data())
                return
        # 未命中任何阈值：继续空闲等待
        self._idle_timer.start(random.randint(*IDLE_TIMEOUT_RANDOM) * 1000)

    def _reset_idle_timer(self):
        # 交互结束后重置空闲计时；动作/稀有动画播放期间由播完后的
        # 归位逻辑负责重启，故此处仅处理待机状态
        if self.state in (IDLE_DAY, IDLE_NIGHT):
            self._idle_timer.start(random.randint(*IDLE_TIMEOUT_RANDOM) * 1000)

    def _check_time(self):
        # 仅在待机状态下直接切换；ACTION/RARE 等动画结束后自然切换
        want = IDLE_NIGHT if is_night() else IDLE_DAY
        if self.state in (IDLE_DAY, IDLE_NIGHT) and self.state != want:
            self._enter_idle()

    # ------------------------------------------------------------- 鼠标
    def mousePressEvent(self, event):
        if event.button() == Qt.MiddleButton:
            self._play_want()
            return
        if event.button() == Qt.LeftButton:
            if sys.platform.startswith("linux"):
                if event.modifiers() & Qt.ShiftModifier:
                    self._toggle_raise_panel()
                    return
            else:
                if event.modifiers() & Qt.AltModifier:
                    self._toggle_raise_panel()
                    return
            if event.modifiers() & Qt.ControlModifier:
                self._ctrl_click_pressed = True
                self._press_pos = event.globalPosition().toPoint()
                return
            self._press_pos = event.globalPosition().toPoint()
            self._drag_offset = (
                event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            )
            self._dragged = False
        if event.button() == Qt.RightButton:
            pass  # 由 contextMenuEvent 弹出右键菜单

    def _toggle_raise_panel(self):
        """Alt + 左键：切换养成数据面板（养成系统关闭时不响应）。"""
        if not self.raise_system.is_enabled():
            self._raise_panel.hide()
            return
        if self._raise_panel.isVisible():
            self._raise_panel.hide()
            return
        self._raise_panel.refresh(self.raise_system.get_panel_data())
        self._raise_panel.show()

    def mouseMoveEvent(self, event):
        if self._drag_offset is None or not (event.buttons() & Qt.LeftButton):
            return
        pos = event.globalPosition().toPoint()
        if not self._dragged:
            if (pos - self._press_pos).manhattanLength() < DRAG_THRESHOLD:
                return
            self._dragged = True
            self._click_timer.stop()
            # 拖动全程循环播放“上吊.gif”
            self.state = DRAG
            self._play(ACTION_GIFS["drag"], loops=0)
            self._show_action_line("drag")
        # 目标位置钳制在屏幕工作区内，避免窗口被拖出屏幕看不见
        self.move(self._clamp_pos(pos - self._drag_offset, pos))

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._ctrl_click_pressed:
            self._ctrl_click_pressed = False
            if (
                self._press_pos is not None
                and (event.globalPosition().toPoint() - self._press_pos).manhattanLength()
                < DRAG_THRESHOLD
            ):
                open_netease_playlist()
            self._press_pos = None
            return
        if event.button() != Qt.LeftButton:
            return
        if self._dragged:
            self._dragged = False
            self._drag_offset = None
            self._check_edges()
            # 拖动松手时立即关闭拖动文案气泡；若队列里还有待显示的优先提醒则继续弹出
            self._bubble.hide()
            self._drain_priority_bubble_queue()
            # 拖动期间倒计时归零：松手后立即补播“大叫.gif”
            if self._pending_shout:
                self._pending_shout = False
                self._play_action("shout")
        elif self._suppress_click:
            # 双击后的第二次松手：不再当作候选单击，也不再计数
            self._suppress_click = False
        elif (
            self._press_pos is not None
            and (event.globalPosition().toPoint() - self._press_pos).manhattanLength()
            < DRAG_THRESHOLD
        ):
            # 候选单击：先不计数，等待双击判定时间；
            # 超时确认为单击后才计入连击窗口并给出反应，
            # 否则若是双击（第一次松手不可能是计数后的状态），
            # 计数器为 0 的孤立双击才能真正保持不计数
            self._click_timer.start(QApplication.doubleClickInterval())
        self._drag_offset = None

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._on_double_click()

    def _on_double_click(self):
        self._click_timer.stop()
        self._suppress_click = True
        if self._click_count == 0:
            # 计数器为 0 时的双击：直接触发“变态”，并定位到计数 2，
            # 使后续连点能正常进入“慌/生气”，避免反复卡在同一级
            self._click_count = 2
            self._interaction_timer.start(CLICK_WINDOW_MS)
            self._play_action("shock")
            return
        self._register_interaction()
        self._play_click_reaction()

    def _register_interaction(self):
        """累计一次点击互动，并重新开始 10 秒计数窗口。"""
        self._click_count += 1
        self._interaction_timer.start(CLICK_WINDOW_MS)

    def _reset_click_count(self):
        self._click_count = 0

    def _click_reaction(self):
        return CLICK_REACTIONS.get(min(self._click_count, 4), "angry")

    def _play_click_reaction(self):
        """播放当前连击次数对应的反应。

        处于摸头/变态/慌/生气反应中：超过 5 秒没有互动即重置计数
        （常规计数窗口为 10 秒）。
        """
        self._play_action(self._click_reaction())
        self._interaction_timer.start(CLICK_REACTION_RESET_MS)

    def _on_single_click(self):
        # 双击判定时间已过，确认是单击：此刻才计入连击窗口
        self._register_interaction()
        self._play_click_reaction()
        # 存在未完成任务时，弹出便签任务提醒
        self._maybe_remind_task()

    # ------------------------------------------------------------- 贴边停靠
    def _clamp_pos(self, top_left, ref_point):
        """把窗口左上角钳制在 ref_point 所在屏幕的工作区内。"""
        screen = QGuiApplication.screenAt(ref_point)
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        avail = screen.availableGeometry()
        x = min(max(top_left.x(), avail.left()), avail.right() - self.width() + 1)
        y = min(max(top_left.y(), avail.top()), avail.bottom() - self.height() + 1)
        return QPoint(x, y)

    def _check_edges(self, hover_resume=False):
        """拖动松手后（或动作播完后）检测四边缘：贴边甚至部分越出均判定为停靠。"""
        screen = QGuiApplication.screenAt(self.frameGeometry().center())
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        avail = screen.availableGeometry()
        geo = self.frameGeometry()
        if geo.right() >= avail.right() - EDGE_TOLERANCE:
            self._enter_wall("right", hover_resume)
        elif geo.left() <= avail.left() + EDGE_TOLERANCE:
            self._enter_wall("left", hover_resume)
        elif geo.bottom() >= avail.bottom() - EDGE_TOLERANCE:
            self._enter_wall("bottom", hover_resume)
        elif geo.top() <= avail.top() + EDGE_TOLERANCE:
            self._enter_wall("top", hover_resume)
        else:
            self._enter_idle()

    def _enter_wall(self, edge, hover_resume=False):
        """进入贴边停靠：左右扶墙（左侧镜像），上下纸箱（上侧颠倒）。

        停靠初始定格在第 0 帧（桌宠藏在边缘后）；hover_resume 用于互动动作
        播完后的恢复：若鼠标正悬停在桌宠身上则直接继续循环播放。
        """
        key, mirrored, flipped, _freeze = WALL_EDGES[edge]
        self.state = WALL
        self._wall_edge = edge
        self._play(
            ACTION_GIFS[key],
            loops=0,
            mirrored=mirrored,
            flipped=flipped,
            pingpong=True,
        )
        if self.player is not None and not (hover_resume and self.underMouse()):
            self.player.show_frame(0)

    def enterEvent(self, event):
        # 停靠状态下鼠标移到桌宠身上：播放 GIF，桌宠探头
        if self.state == WALL and self.player is not None:
            self.player.play(0)
        # 悬停停留 2 秒后等概率触发“贴贴”或“我喜欢你”
        self._hover_stick_timer.start(HOVER_TRIGGER_MS)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover_stick_timer.stop()
        # 停靠状态下鼠标离开：定格在“露只手扒着墙”的一帧
        if self.state == WALL and self.player is not None:
            _key, _m, _f, freeze = WALL_EDGES[self._wall_edge]
            self.player.show_frame(freeze)
        super().leaveEvent(event)

    def _can_hover_interact(self):
        """悬停互动仅在待机/停靠状态、鼠标仍在身上且冷却结束后触发。"""
        return (
            self.isVisible()
            and self.underMouse()
            and self.state in (IDLE_DAY, IDLE_NIGHT, WALL)
            and time.time() - self._last_hover_trigger >= HOVER_COOLDOWN_S
        )

    def _on_hover_stick(self):
        if not self._can_hover_interact():
            return
        # 等概率二选一，让 p(贴贴) == p(我喜欢你)
        self._last_hover_trigger = time.time()
        self._play_action("menu_stick" if random.random() < 0.5 else "menu_like")

    def wheelEvent(self, event):
        """滚轮直接互动：上滚“喝点”，下滚“打call”。"""
        if self.state == DRAG:
            return
        delta = event.angleDelta().y()
        if delta > 0:
            self._play_action("menu_drink")
        elif delta < 0:
            self._play_action("menu_call")

    # ------------------------------------------------------------- 浮层定位
    def place_overlays(self):
        """倒计时与气泡浮层跟随桌宠：优先放正上方，无空间则放正下方。"""
        if not self.isVisible():
            return
        screen = QGuiApplication.screenAt(self.frameGeometry().center())
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        avail = screen.availableGeometry()
        geo = self.frameGeometry()

        def clamp_x(x, w):
            return min(max(x, avail.left()), avail.right() - w + 1)

        countdown_below = False
        if self._countdown_widget.isVisible():
            w = self._countdown_widget
            x = clamp_x(geo.center().x() - w.width() // 2, w.width())
            y = geo.top() - w.height() - 8
            if y < avail.top():
                y = geo.bottom() + 8
                countdown_below = True
            w.move(x, y)

        if self._bubble.isVisible():
            w = self._bubble
            x = clamp_x(geo.center().x() - w.width() // 2, w.width())
            y = geo.bottom() + 8
            if countdown_below:
                y = self._countdown_widget.y() + self._countdown_widget.height() + 6
            if y + w.height() > avail.bottom() + 1:
                y = geo.top() - w.height() - 8
            w.move(x, y)

        if self._raise_panel.isVisible():
            self._raise_panel.refresh(self.raise_system.get_panel_data())

    def moveEvent(self, event):
        super().moveEvent(event)
        self.place_overlays()

    def showEvent(self, event):
        super().showEvent(event)
        if self._countdown_end is not None:
            self._countdown_widget.show()
        if self._raise_panel.isVisible():
            self._raise_panel.show()
        # 始终置顶开启时，窗口每次显示都用 Windows API 再置顶一次兜底
        if self.settings.get("always_on_top", True) and sys.platform == "win32":
            set_win_topmost(int(self.winId()), True)
        self.place_overlays()

    def hideEvent(self, event):
        self._priority_bubble_queue.clear()
        self._bubble.hide()
        self._countdown_widget.hide()
        self._raise_panel.hide()
        super().hideEvent(event)

    # ------------------------------------------------------------- 任务与提醒
    def _pending_tasks(self):
        return [
            m for m in self.memories if m.get("is_task") and not m.get("done")
        ]

    def _format_ddl_remind_msg(self, dt, text, now, today):
        """ Building message for DDL remind."""
        overdue_days = (today - dt.date()).days
        if overdue_days > 0:
            return "「{}」已经过期 {} 天啦！".format(text, overdue_days)
        if dt <= now:
            return "「{}」已经过期啦！".format(text)
        return "「{}」今天就是截止日啦！".format(text)

    def _push_priority_bubbles(self, messages, ms=BUBBLE_SHOW_MS):
        """优先气泡入队；若当前无优先气泡则立即显示首条，其余顺序播放。"""
        if not messages or not self.isVisible():
            return
        items = [(text, ms) for text in messages]
        if self._bubble.isVisible() and self._bubble.is_priority:
            # 正在播放 DDL/任务提醒：只追加，避免重置计时器导致队列卡住
            self._priority_bubble_queue.extend(items)
            return
        first_msg, first_ms = items[0]
        self._priority_bubble_queue.extend(items[1:])
        self._bubble.show_text(first_msg, ms=first_ms, priority=True)

    def _enqueue_priority_bubbles(self, messages, ms=BUBBLE_SHOW_MS):
        self._push_priority_bubbles(messages, ms=ms)

    def _drain_priority_bubble_queue(self):
        if self._bubble.isVisible() or not self._priority_bubble_queue:
            return
        text, ms = self._priority_bubble_queue.pop(0)
        self._bubble.show_text(text, ms=ms, priority=True)

    def _maybe_remind_task(self):
        """单击互动时：若存在未完成任务，依次提醒全部未完成任务。"""
        tasks = self._pending_tasks()
        if not tasks or not self.isVisible():
            return
        messages = [
            random.choice(TASK_REMINDERS).replace("{}", t["text"])
            for t in reversed(tasks)
        ]
        self._push_priority_bubbles(messages)

    def _maybe_remind_ddl(self):
        """待机时提醒临近/已过期的任务截止日期（至少间隔 DDL_REMIND_S）。"""
        if not self.isVisible():
            return
        now = datetime.now()
        if self._last_ddl_remind is not None and (
            now - self._last_ddl_remind
        ).total_seconds() < DDL_REMIND_S:
            return
        today = now.date()
        urgent = []
        for m in self._pending_tasks():
            dt = parse_deadline(m.get("deadline"))
            if dt is None:
                continue
            if dt.date() <= today:  # 今天截止或已过期
                urgent.append((dt, m["text"]))
        if not urgent:
            return
        urgent.sort(key=lambda item: (item[0], item[1]))
        messages = [
            self._format_ddl_remind_msg(dt, text, now, today)
            for dt, text in urgent
        ]
        self._last_ddl_remind = now
        self._enqueue_priority_bubbles(messages)

    def contextMenuEvent(self, event):
        menu = RoundMenu(parent=self)
        # 第 1 组：纯互动
        menu.addAction(Action(
            FluentIcon.CAFE, "喝点",
            triggered=lambda: self._play_action("menu_drink")))
        menu.addAction(Action(
            FluentIcon.PEOPLE, "贴贴",
            triggered=lambda: self._play_action("menu_stick")))
        menu.addAction(Action(
            FluentIcon.HEART, "我喜欢你",
            triggered=lambda: self._play_action("menu_like")))
        menu.addAction(Action(
            self._text_icon("\\要/", size=30, bold=False, font_size=16), "打call",
            triggered=lambda: self._play_action("menu_call")))
        menu.addSeparator()
        # 第 2 组：实用功能
        menu.addAction(Action(
            FluentIcon.ADD, "创造记忆", triggered=self._create_memory))
        menu.addAction(Action(
            FluentIcon.SAVE, "雲储存", triggered=self._show_todo))
        menu.addAction(Action(
            FluentIcon.MUSIC, "雲磁带", triggered=self._show_cloud_tape))
        menu.addAction(Action(
            FluentIcon.RINGER, "设置提醒", triggered=self._set_reminder))
        menu.addAction(Action(
            FluentIcon.CLIPPING_TOOL, "截图", triggered=self._on_screenshot))
        menu.addSeparator()
        # 第 3 组：窗口控制
        menu.addAction(Action(
            FluentIcon.HIDE, "隐藏", triggered=self.hide))
        click_through_action = Action(
            self._click_through_icon(), "鼠标穿透", triggered=self._toggle_click_through
        )
        click_through_action.setCheckable(True)
        click_through_action.setChecked(self.settings.get("click_through", False))
        menu.addAction(click_through_action)
        menu.exec(event.globalPos())
        # 菜单已关闭：取消未选任何项时也要重置空闲计时
        # （选了互动项则状态已是 ACTION，守卫会跳过）
        self._reset_idle_timer()

    def _text_icon(self, text, size, bold, font_size, color=Qt.black):
        """把短字符串渲染成可当作菜单图标的 QIcon。"""
        pix = QPixmap(size, size)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.TextAntialiasing)
        font = painter.font()
        font.setPixelSize(font_size if font_size is not None else max(8, size // 2))
        font.setBold(bold)
        painter.setFont(font)
        painter.setPen(QPen(color))
        painter.drawText(pix.rect(), Qt.AlignCenter, text)
        painter.end()
        return QIcon(pix)

    def _click_through_icon(self):
        """鼠标穿透菜单项图标：鼠标指针向下穿过窗口。"""
        pix = QPixmap(16, 16)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.Antialiasing)
        pen = QPen(Qt.black)
        pen.setWidthF(1.5)
        pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)
        # 鼠标指针（左侧）
        painter.drawLine(3, 2, 3, 10)
        painter.drawLine(3, 2, 7, 6)
        painter.drawLine(5, 6, 7, 6)
        painter.drawLine(5, 8, 7, 6)
        # 向下箭头（右侧）表示“穿透”
        painter.drawLine(10, 3, 10, 12)
        painter.drawLine(8, 10, 10, 12)
        painter.drawLine(12, 10, 10, 12)
        painter.end()
        return QIcon(pix)

    def _toggle_click_through(self):
        self.apply_click_through(not self.settings.get("click_through", False))

    # ------------------------------------------------------------- 拖放
    def dragEnterEvent(self, event):
        mime = event.mimeData()
        if mime.hasUrls() or mime.hasText():
            event.acceptProposedAction()

    def dropEvent(self, event):
        mime = event.mimeData()
        urls = [u for u in mime.urls() if u.isLocalFile()] if mime.hasUrls() else []
        if urls and not self.settings.get("file_feed", True):
            # 设置中关闭了投喂功能：忽略文件拖入，不播放动画也不删除
            return
        if urls:
            # 文件拖入投喂：播放“吃东西”动画并移入回收站
            self._play_action("eat")
            if send2trash is not None:
                for url in urls:
                    try:
                        # toLocalFile() 返回正斜杠路径，send2trash 的
                        # Windows 后端要求原生反斜杠，必须先归一化
                        send2trash(os.path.normpath(url.toLocalFile()))
                    except Exception:
                        _log_error(traceback.format_exc())
        elif mime.hasText():
            # 纯文本拖入：默认存入记忆并播放 yes；仅当内容为空或
            # 落盘失败时才播放 question（规格见 AGENTS.md 6.5）
            text = mime.text().strip()
            if text:
                self._add_memory(text)
                saved = self.memories_changed()
                if not saved:
                    # 落盘失败：回滚这条记忆，按“无法存入”处理
                    self.memories.pop()
                    self.memories_changed()
                self._play_action("yes" if saved else "question")
                if saved and self.raise_system.is_enabled():
                    changes = self.raise_system.apply_interaction("text_drop")
                    if changes:
                        self._show_floating_text(changes)
                        if self._raise_panel.isVisible():
                            self._raise_panel.refresh(self.raise_system.get_panel_data())
            else:
                self._play_action("question")
        event.acceptProposedAction()

    # ------------------------------------------------------------- 记忆存储
    def _load_memories(self):
        """启动时从 %APPDATA%/PetMemory.json 恢复记忆；文件缺失或损坏按空记忆处理。

        兼容旧版纯字符串格式（"[YYYY-MM-DD HH:MM] 内容"），加载时迁移为字典。
        """
        try:
            with open(cst.MEMORY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            return
        if not isinstance(data, list):
            return
        for item in data:
            mem = self._sanitize_memory(item)
            if mem is not None:
                self.memories.append(mem)

    @staticmethod
    def _sanitize_memory(item):
        """把一条持久化记录规范化为记忆字典；无法识别时返回 None。"""
        if isinstance(item, str):
            m = re.match(r"^\[(?P<ts>[^\]]+)\]\s*(?P<text>.*)$", item)
            if m:
                ts, text = m.group("ts"), m.group("text")
            else:
                ts, text = datetime.now().strftime("%Y-%m-%d %H:%M"), item
            if not text.strip():
                return None
            return {
                "text": text,
                "ts": ts,
                "color": random.choice(NOTE_COLORS),
                "is_task": False,
                "done": False,
                "deadline": None,
            }
        if isinstance(item, dict) and str(item.get("text", "")).strip():
            return {
                "text": str(item.get("text", "")),
                "ts": str(item.get("ts") or datetime.now().strftime("%Y-%m-%d %H:%M")),
                "color": item.get("color")
                if item.get("color") in NOTE_COLORS
                else random.choice(NOTE_COLORS),
                "is_task": bool(item.get("is_task")),
                "done": bool(item.get("done")),
                "deadline": item.get("deadline") or None,
            }
        return None

    def _save_memories(self):
        """记忆变动后落盘；写盘失败不影响程序运行，返回是否成功。"""
        try:
            with open(cst.MEMORY_FILE, "w", encoding="utf-8") as f:
                json.dump(list(self.memories), f, ensure_ascii=False)
            return True
        except Exception:
            return False

    def _add_memory(self, text):
        """追加一条新记忆（纯记忆，非任务），返回记忆字典。"""
        mem = {
            "text": text.strip(),
            "ts": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "color": random.choice(NOTE_COLORS),
            "is_task": False,
            "done": False,
            "deadline": None,
        }
        self.memories.append(mem)
        return mem

    def memories_changed(self):
        """记忆任何变动后的统一入口：落盘 + 刷新待办窗口，返回落盘是否成功。"""
        ok = self._save_memories()
        if self._todo is not None:
            self._todo.refresh()
        return ok

    def delete_memory(self, mem):
        items = list(self.memories)
        for i, m in enumerate(items):
            if m is mem:
                del items[i]
                break
        self.memories = deque(items, maxlen=333)
        self.memories_changed()

    def move_memory(self, mem, up):
        """调整顺序：up=True 向列表上方（更新）移动一位，否则向下方移动一位。"""
        items = list(self.memories)
        idx = None
        for i, m in enumerate(items):
            if m is mem:
                idx = i
                break
        if idx is None:
            return
        # 展示顺序为 deque 的逆序：上移 = 向队尾靠，下移 = 向队头靠
        j = idx + 1 if up else idx - 1
        if not (0 <= j < len(items)):
            return
        items[idx], items[j] = items[j], items[idx]
        self.memories = deque(items, maxlen=333)
        self.memories_changed()

    def export_memories(self, directory=None):
        """将全部记忆导出为 txt（默认保存到用户桌面），返回文件路径。

        无记忆时返回 None；写盘失败抛异常由调用方处理。
        """
        if not self.memories:
            return None
        if directory is None:
            directory = desktop_path()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = "雲储存_{}则记忆_{}.txt".format(len(self.memories), stamp)
        path = os.path.join(directory, filename)
        lines = [
            "[{}] {}".format(m.get("ts", ""), m.get("text", ""))
            for m in self.memories
        ]
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        return path


    # -------------------------------------------------------------
    # 实用功能
    # -------------------------------------------------------------
    def _exec_fluent_dialog(self, dlg):
        """以 DDL一览 样式显示 Fluent 对话框：保留默认遮罩与卡片样式，全屏居中。"""
        # 桌宠窗口很小，直接以它为父会把遮罩对话框裁到不可读；
        # 脱离父窗口后把对话框铺满整个屏幕工作区，让 MaskDialogBase 的
        # 灰色遮罩与居中卡片自然呈现出和 DDL一览 一致的 Fluent 样式。
        screen = QGuiApplication.screenAt(self.frameGeometry().center())
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        geo = screen.availableGeometry()

        dlg.setParent(None)
        dlg.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint | Qt.Tool)
        dlg.widget.setMinimumWidth(420)
        dlg.setGeometry(geo)
        dlg.windowMask.resize(dlg.size())

        if isinstance(dlg, MessageBox):
            QTimer.singleShot(DIALOG_AUTOCLOSE_MS, dlg.reject)

        return dlg.exec()

    def _create_memory(self):
        dlg = MemoryDialog(self)
        if self._exec_fluent_dialog(dlg) == QDialog.Accepted and dlg.text():
            self._add_memory(dlg.text())
            self.memories_changed()
            self._play_action("yes")
            if self.raise_system.is_enabled():
                changes = self.raise_system.apply_interaction("create_memory")
                if changes:
                    self._show_floating_text(changes)
                    if self._raise_panel.isVisible():
                        self._raise_panel.refresh(self.raise_system.get_panel_data())
        dlg.deleteLater()
        self._reset_idle_timer()

    def _show_todo(self):
        """打开雲储存/待办清单窗口（便签条样式）。"""
        if self._todo is None:
            self._todo = TodoWindow(self)
        self._todo.refresh()
        self._todo.show()
        self._todo.raise_()
        self._todo.activateWindow()
        self._reset_idle_timer()

    def _show_cloud_tape(self):
        """在屏幕底部居中打开雲磁带播放器。"""
        # 延迟导入 Qt Multimedia 与 CloudTapePlayer，避免在桌宠主窗口
        # 初始化阶段就加载 FFmpeg 后端，减少与其他模块的冲突。
        try:
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        except ImportError:
            QAudioOutput = None
            QMediaPlayer = None
        if QMediaPlayer is None or QAudioOutput is None:
            box = MessageBox(
                "雲磁带",
                "当前运行环境缺少媒体播放组件，雲磁带功能不可用。",
                self,
            )
            box.hideCancelButton()
            self._exec_fluent_dialog(box)
            box.deleteLater()
            self._reset_idle_timer()
            return
        from .cloud_tape import CloudTapePlayer
        if self._cloud_tape is None:
            self._cloud_tape = CloudTapePlayer(self)
            self._cloud_tape.playback_started.connect(self._on_cloud_tape_play)
        screen = QGuiApplication.screenAt(self.frameGeometry().center())
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        geo = screen.availableGeometry()
        self._cloud_tape.move(
            geo.center().x() - self._cloud_tape.width() // 2,
            geo.bottom() - self._cloud_tape.height() - 40,
        )
        # 延迟到下一个事件循环再 show，避免在右键菜单的事件处理中
        # 直接创建/显示窗口触发 native window 冲突。
        QTimer.singleShot(0, self._cloud_tape.show)
        QTimer.singleShot(0, self._cloud_tape.raise_)
        QTimer.singleShot(0, self._cloud_tape.activateWindow)
        self._reset_idle_timer()

    def _on_cloud_tape_play(self):
        """雲磁带成功开始播放曲目：结算实用功能养成奖励。"""
        if not self.raise_system.is_enabled():
            return
        changes = self.raise_system.apply_interaction("cloud_tape_play")
        if changes:
            self._show_floating_text(changes)
            if self._raise_panel.isVisible():
                self._raise_panel.refresh(self.raise_system.get_panel_data())

    def _on_screenshot(self):
        """触发系统截图：成功调用时结算实用功能养成奖励。"""
        success = trigger_screenshot()
        if success and self.raise_system.is_enabled():
            changes = self.raise_system.apply_interaction("screenshot")
            if changes:
                self._show_floating_text(changes)
                if self._raise_panel.isVisible():
                    self._raise_panel.refresh(self.raise_system.get_panel_data())
        self._reset_idle_timer()

    def _set_reminder(self):
        dlg = ReminderDialog(self)
        if self._exec_fluent_dialog(dlg) == QDialog.Accepted:
            # 旧倒计时直接取消，重新开始；前台浮层立即显示
            self._countdown_end = dlg.end_time()
            self._countdown_timer.start(COUNTDOWN_TICK_MS)
            self._countdown_tick()
            self._play_action("tongue")
            if self.raise_system.is_enabled():
                changes = self.raise_system.food_reward()
                if changes:
                    self._show_floating_text(changes)
                    if self._raise_panel.isVisible():
                        self._raise_panel.refresh(self.raise_system.get_panel_data())
        dlg.deleteLater()
        self._reset_idle_timer()

    def _countdown_tick(self):
        if self._countdown_end is None:
            self._countdown_timer.stop()
            self._countdown_widget.hide()
            return
        remain = (self._countdown_end - datetime.now()).total_seconds()
        if remain <= 0:
            self._countdown_end = None
            self._countdown_timer.stop()
            self._countdown_widget.hide()
            if self.tray is not None:
                self.tray.showMessage(APP_NAME, "时间到！", QIcon(), 5000)
            if self.state in (ACTION, RARE, DRAG):
                self._pending_shout = True  # 等当前动画结束/松手后立即播放
            else:
                self._play_action("shout")
            return
        secs = int(remain) + 1
        self._countdown_widget.set_text(
            "倒计时 {:02d}:{:02d}".format(*divmod(secs, 60))
        )
        if self.isVisible() and not self._countdown_widget.isVisible():
            self._countdown_widget.show()
        self.place_overlays()

    def _clear_memory(self, parent=None):
        """清空全部记忆。parent 为 None 时以桌宠为父全屏遮罩；parent 为窗口时以该窗口为父。"""
        dlg_parent = parent if parent is not None else self
        if not self.memories:
            box = MessageBox("清空记忆", "现在还没有任何记忆。", dlg_parent)
            box.hideCancelButton()
            QTimer.singleShot(DIALOG_AUTOCLOSE_MS, box.reject)
            box.exec()
            box.deleteLater()
            self._reset_idle_timer()
            return
        box = MessageBox(
            "清空记忆",
            "确定要清空全部 {} 条记忆吗？".format(len(self.memories)),
            dlg_parent,
        )
        box.yesButton.setText("清空")
        box.cancelButton.setText("取消")
        QTimer.singleShot(DIALOG_AUTOCLOSE_MS, box.reject)
        if box.exec() == QDialog.Accepted:
            self.memories.clear()
            self.memories_changed()
        box.deleteLater()
        self._reset_idle_timer()

    def _calc_window_flags(self):
        """根据当前 settings 计算QWidget的 windowFlags。"""
        flags = Qt.FramelessWindowHint | Qt.Tool
        always_on_top = self.settings.get("always_on_top", True)
        click_through = self.settings.get("click_through", False)
        if always_on_top:
            flags |= Qt.WindowStaysOnTopHint
        if click_through:
            flags |= Qt.WindowTransparentForInput
        return flags

    def _set_mask_linux(self, on):
        if on:
            self.setMask(QRegion(0, 0, 0, 0))
        else:
            self.clearMask()

    # ------------------------------------------------------------- 设置
    def apply_always_on_top(self, on):
        """切换桌宠与浮层的置顶标志并落盘。"""
        on = bool(on)
        self.settings["always_on_top"] = on
        save_settings(self.settings)
        for w in (self._bubble, self._countdown_widget, self._raise_panel):
            flags = w.windowFlags()
            if on:
                flags |= Qt.WindowStaysOnTopHint
            else:
                flags &= ~Qt.WindowStaysOnTopHint
            w.setWindowFlags(flags)
        visible = self.isVisible()
        self.setWindowFlags(self._calc_window_flags())
        if visible:
            self.show()
        # Windows 下再用 SetWindowPos 兜底，减少极偶发的置顶失效
        if sys.platform == "win32":
            set_win_topmost(int(self.winId()), on)
        if sys.platform.startswith("linux"):
            click_through = self.settings.get("click_through", True)
            self._set_mask_linux(click_through)
        # 同步设置面板开关
        if self._settings_window is not None:
            sw = self._settings_window.general_page.top_switch
            sw.blockSignals(True)
            sw.setChecked(on)
            sw.blockSignals(False)

    def apply_auto_start(self, on):
        """切换开机启动：写注册表成功才落盘，失败则回滚开关。"""
        on = bool(on)
        if not set_auto_start(on):
            win = self._settings_window
            if win is not None:
                switch = win.general_page.start_switch
                switch.blockSignals(True)
                switch.setChecked(not on)
                switch.blockSignals(False)
            return
        self.settings["auto_start"] = on
        save_settings(self.settings)

    def apply_file_feed(self, on):
        """切换拖动文件投喂（删除至回收站）功能并落盘。"""
        on = bool(on)
        self.settings["file_feed"] = on
        save_settings(self.settings)
        # 同步设置面板开关
        if self._settings_window is not None:
            sw = self._settings_window.general_page.feed_switch
            sw.blockSignals(True)
            sw.setChecked(on)
            sw.blockSignals(False)

    def apply_auto_clear_done(self, on):
        """切换“完成任务 3.33 秒后自动移出雲储存”并落盘。"""
        on = bool(on)
        self.settings["auto_clear_done"] = on
        save_settings(self.settings)
        # 同步设置面板开关
        if self._settings_window is not None:
            sw = self._settings_window.memory_page.auto_clear_switch
            sw.blockSignals(True)
            sw.setChecked(on)
            sw.blockSignals(False)

    def apply_click_through(self, on):
        """切换鼠标穿透：开启后窗口不接收鼠标/拖动事件，可点击下层窗口。"""
        on = bool(on)
        self.settings["click_through"] = on
        save_settings(self.settings)
        visible = self.isVisible()
        self.setWindowFlags(self._calc_window_flags())
        if visible:
            self.show()
        if sys.platform.startswith("linux"):
            self._set_mask_linux(on)
        # 同步设置面板中的开关状态
        if self._settings_window is not None:
            sw = self._settings_window.general_page.click_switch
            sw.blockSignals(True)
            sw.setChecked(on)
            sw.blockSignals(False)

    def _on_raise_values_changed(self, changes):
        """养成数值变化时刷新面板（浮层由触发点创建）。"""
        if self._raise_panel.isVisible():
            self._raise_panel.refresh(self.raise_system.get_panel_data())

    def _on_raise_milestone(self, index, line):
        """友情台阶解锁：显示新解锁台词。"""
        self._bubble.show_text(line, ms=5000)
        if self._raise_panel.isVisible():
            self._raise_panel.refresh(self.raise_system.get_panel_data())

    def _on_food_falling(self, pic_path):
        """答谢食物掉落动画。"""
        widget = FoodFallWidget(self, pic_path, on_top=self.settings.get("always_on_top", True))
        self._active_floats.append(widget)
        widget.destroyed.connect(lambda obj=widget: self._purge_float(obj))
        widget.show()

    def _on_game_cleared(self):
        """通关庆贺：全屏渐显贺图，停留后自动渐隐（Esc 可提前关闭）。"""
        if self._clear_celebration is not None:
            return
        self._clear_celebration = ClearCelebrationWidget(
            self, on_top=self.settings.get("always_on_top", True)
        )
        self._clear_celebration.destroyed.connect(
            lambda: setattr(self, "_clear_celebration", None)
        )

    def show_settings(self):
        """打开设置面板（通用 / 网络 / 养成 / 关于）。"""
        if self._settings_window is None:
            self._settings_window = SettingsWindow(self)
        self._settings_window.show()
        self._settings_window.raise_()
        self._settings_window.activateWindow()
        self._reset_idle_timer()

    # ------------------------------------------------------------- 其他
    def closeEvent(self, event):
        # 关闭按钮改为隐藏，退出请走托盘菜单
        event.ignore()
        self.hide()


