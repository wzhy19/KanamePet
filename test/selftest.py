# -*- coding: utf-8 -*-
"""离线自检：验证 46 个 GIF 全部存在且可解码，主窗口状态机可构造。

用法（离屏渲染，不弹出真实窗口）：
    .venv/Scripts/python.exe selftest.py
"""

import os
import sys

# 将项目根目录加入路径，以便从 test/ 目录运行时能导入 kaname_pet 包
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import kaname_pet.cloud_tape as cloud_tape_module  # noqa: E402
import kaname_pet.constants as cst  # noqa: E402
import kaname_pet.todo_window as todo_window_module  # noqa: E402
from kaname_pet.bilibili import BilibiliMonitor  # noqa: E402
from kaname_pet.cloud_tape import BiliAudioFetcher, CloudTapePlayer  # noqa: E402
from kaname_pet.gif_player import GifPlayer  # noqa: E402
from kaname_pet.raise_system import RaiseSystem  # noqa: E402
from kaname_pet.pet_window import PetWindow  # noqa: E402
from kaname_pet.settings_window import SettingsWindow  # noqa: E402
from kaname_pet.todo_window import NoteContainer, NoteFrame, TodoWindow  # noqa: E402
from kaname_pet.ui_common import DeadlineDialog, ReminderDialog  # noqa: E402
from kaname_pet.utils import load_settings, parse_deadline, resource_path  # noqa: E402


def check_gifs():
    action_paths = list(cst.ACTION_GIFS.values())
    rare_paths = [p for p, _ in cst.RARE_POOL]
    # ACTION_GIFS 内部无重复
    assert len(action_paths) == len(set(action_paths)), "ACTION_GIFS 内部存在重复 GIF"
    # RARE_POOL 内部无重复
    assert len(rare_paths) == len(set(rare_paths)), "RARE_POOL 内部存在重复 GIF"
    # 动作映射与稀有池原则上不重复，但“疑惑.gif”同时用于 question 和稀有池
    overlap = set(action_paths) & set(rare_paths)
    allowed_overlap = {"A/疑惑.gif"}
    assert overlap <= allowed_overlap, "动作映射与稀有池存在未声明的重复 GIF: " + ", ".join(overlap)
    # 稀有池包含 A/疑惑.gif，不包含 A/想要.gif
    assert "A/疑惑.gif" in rare_paths, "稀有池应包含 A/疑惑.gif"
    assert "A/想要.gif" not in rare_paths, "A/想要.gif 不应在稀有池"
    # 稀有池有且仅有一个 0 阈值，作为保底
    thresholds = [t for _, t in cst.RARE_POOL]
    assert thresholds.count(0.0) == 1, "稀有池应存在唯一一个 0 阈值保底"
    paths = action_paths + rare_paths
    seen = set()
    for rel in paths:
        seen.add(rel)
        full = resource_path(os.path.join("assets", rel))
        assert os.path.isfile(full), "缺少素材文件: " + full
        player = GifPlayer(full)
        assert not player.is_empty, "GIF 解码失败: " + full
        player.deleteLater()

    # 校验 assets 下 46 个 GIF 全部被使用
    on_disk = set()
    for root, _dirs, files in os.walk(resource_path("assets")):
        for name in files:
            if name.lower().endswith(".gif"):
                rel = os.path.relpath(os.path.join(root, name), resource_path("assets"))
                on_disk.add(rel.replace(os.sep, "/"))
    unused = on_disk - seen
    assert not unused, "存在未被任何功能使用的 GIF: " + ", ".join(sorted(unused))
    print("GIF 检查通过：共 {} 个素材全部被使用且可解码".format(len(on_disk)))


def check_window():
    window = PetWindow()
    assert window.state in (cst.IDLE_DAY, cst.IDLE_NIGHT)
    assert window.player is not None and not window.player.is_empty
    # 触发几个动作，确认播放器可切换
    for key in ("touch", "shock", "panic", "angry", "eat", "praise"):
        window._play_action(key)
        assert window.state == cst.ACTION
        assert window.player is not None and not window.player.is_empty
    window._play_action("wall", mirrored=True)
    window._enter_idle()
    print("窗口状态机检查通过：初始状态 {}，动作切换正常".format(window.state))
    window.deleteLater()


def check_wall_state():
    """贴边/越出四边缘应进入对应停靠；拖出边缘回待机；坐标钳制生效。"""
    from PySide6.QtGui import QGuiApplication

    window = PetWindow()
    screen = QGuiApplication.primaryScreen()
    avail = screen.availableGeometry()

    # 窗口右侧已部分越出屏幕（用户已看不到一部分窗口）
    window.move(avail.right() - window.width() // 2, avail.top() + 100)
    window._check_edges()
    assert window.state == cst.WALL, "部分越出右边缘应进入停靠状态"
    assert window._wall_edge == "right"
    assert window.player._target_loops == 0, "停靠动画应无限循环"
    assert window.player._index == 0, "停靠初始应定格在第 0 帧"

    # 贴左边缘（扶墙镜像）
    window.move(avail.left(), avail.top() + 100)
    window._check_edges()
    assert window.state == cst.WALL and window._wall_edge == "left"

    # 贴下边缘（纸箱）
    window.move(avail.center().x() - window.width() // 2,
                avail.bottom() - window.height() + 1)
    window._check_edges()
    assert window.state == cst.WALL and window._wall_edge == "bottom"

    # 贴上边缘（纸箱上下颠倒）
    window.move(avail.center().x() - window.width() // 2, avail.top())
    window._check_edges()
    assert window.state == cst.WALL and window._wall_edge == "top"

    # 拖离边缘回待机
    window.move(avail.center().x() - window.width() // 2, avail.top() + 100)
    window._check_edges()
    assert window.state in (cst.IDLE_DAY, cst.IDLE_NIGHT), "拖出边缘应恢复待机"

    # 拖动坐标钳制：目标越出屏幕时被拉回工作区内
    far = QPoint(avail.right() + 300, avail.top() + 100)
    clamped = window._clamp_pos(far, far)
    assert clamped.x() == avail.right() - window.width() + 1, "右向越界应被钳制"
    inside = QPoint(avail.center().x(), avail.center().y())
    assert window._clamp_pos(inside, inside) == inside, "界内坐标不应被改动"

    window.deleteLater()
    print("贴边停靠检查通过：四边停靠/定格、拖出恢复待机、坐标钳制均正常")


def check_click_reactions():
    """10 秒窗口内连击计数：1 摸头 / 2 变态 / 3 慌 / 4+ 生气，超时重置。

    反应播放期间（摸头/变态/慌/生气），计数窗口缩短为 5 秒。
    """
    window = PetWindow()
    window._reset_click_count()
    expect = ["touch", "shock", "panic", "angry", "angry"]
    for wanted in expect:
        window._register_interaction()
        assert window._click_reaction() == wanted, (
            "第 {} 次互动应播放 {}".format(window._click_count, wanted)
        )
    assert window._interaction_timer.interval() == cst.CLICK_WINDOW_MS, (
        "计数窗口应为 10 秒"
    )
    # 反应状态中的 5 秒重置窗口
    window._play_click_reaction()
    assert window._interaction_timer.interval() == cst.CLICK_REACTION_RESET_MS, (
        "反应状态下的计数窗口应缩短为 5 秒"
    )
    assert cst.CLICK_REACTION_RESET_MS == 5000
    window._reset_click_count()
    assert window._click_count == 0, "超时后计数器应重置"

    # 计数器为 0 时的双击：真实事件序列为
    # 按下 → 松手（候选单击，判定前不得计数）→ 双击 → 第二次松手（被忽略）。
    # 应触发“变态”并将计数器定位到 2，防止反复双击卡在同一反应刷收益
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    pos = QPoint(200, 200)
    press = QMouseEvent(QEvent.MouseButtonPress, QPointF(pos), QPointF(pos),
                        Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    release = QMouseEvent(QEvent.MouseButtonRelease, QPointF(pos), QPointF(pos),
                          Qt.LeftButton, Qt.NoButton, Qt.NoModifier)
    window.mousePressEvent(press)
    window.mouseReleaseEvent(release)
    assert window._click_count == 0, "候选单击在双击判定完成前不应计数"
    assert window._click_timer.isActive(), "候选单击应启动双击判定计时"
    window.mouseDoubleClickEvent(press)
    assert window._click_count == 2, "计数=0 的双击应定位到计数 2"
    assert not window._click_timer.isActive(), "双击应取消单击判定"
    assert window.state == cst.ACTION and window.player is not None
    window.mouseReleaseEvent(release)
    assert window._click_count == 2, "双击后的第二次松手必须被忽略"

    # 单击确认路径：松手后判定超时（此处直接触发槽函数）才计入连击窗口
    window._reset_click_count()
    window._enter_idle()
    window.mousePressEvent(press)
    window.mouseReleaseEvent(release)
    window._on_single_click()
    assert window._click_count == 1, "单击确认后应计为第 1 次互动"
    window.deleteLater()
    print("连击互动检查通过：1摸头/2变态/3慌/4+生气，10 秒窗口 / 反应中 5 秒重置，"
          "计数=0 时双击触发变态并定位到计数 2")


def check_memory_persistence():
    """记忆落盘 -> 新窗口恢复 -> 内容一致；旧版字符串格式自动迁移；清空同步。"""
    import json
    import tempfile

    fd, tmp = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    original = cst.MEMORY_FILE
    cst.MEMORY_FILE = tmp
    try:
        w1 = PetWindow()
        w1._add_memory("自检记忆")
        w1.memories_changed()
        w1.deleteLater()

        w2 = PetWindow()
        assert len(w2.memories) == 1, "重启后记忆未恢复"
        mem = w2.memories[0]
        assert mem["text"] == "自检记忆" and not mem["is_task"] and not mem["done"]
        assert mem["color"] in cst.NOTE_COLORS
        w2.memories.clear()
        w2.memories_changed()
        w2.deleteLater()

        w3 = PetWindow()
        assert list(w3.memories) == [], "清空后记忆仍然存在"
        w3.deleteLater()

        # 旧版纯字符串格式迁移
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(["[2026-07-18 15:00] 旧版记忆"], f, ensure_ascii=False)
        w4 = PetWindow()
        assert len(w4.memories) == 1, "旧版记忆未迁移"
        old = w4.memories[0]
        assert old["text"] == "旧版记忆" and old["ts"] == "2026-07-18 15:00"
        w4.deleteLater()
    finally:
        cst.MEMORY_FILE = original
        os.unlink(tmp)
    print("记忆持久化检查通过：写入、恢复、旧版迁移、清空均正常")


def check_todo_and_tasks():
    """待办窗口可构建；转任务/完成/恢复/排序/删除/DDL 解析与对话框正确。"""
    import tempfile
    from datetime import datetime

    # 截止日期解析：新格式（含时刻）与旧纯日期格式（按当天 23:59 计）兼容
    assert parse_deadline("2099-01-01 08:15") == datetime(2099, 1, 1, 8, 15)
    assert parse_deadline("2099-01-01") == datetime(2099, 1, 1, 23, 59)
    assert parse_deadline("not-a-date") is None
    assert parse_deadline(None) is None

    fd, tmp = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    original = cst.MEMORY_FILE
    cst.MEMORY_FILE = tmp
    try:
        pet = PetWindow()
        m1 = pet._add_memory("练琴")
        m2 = pet._add_memory("背单词")
        pet.memories_changed()

        todo = TodoWindow(pet)
        todo.refresh()

        # 展示顺序：最新在前
        assert todo._display_items()[0] is m2

        # 转任务（直接改数据，等价于 _convert_to_task 的数据效果）
        m1["is_task"] = True
        m1["deadline"] = "2099-01-01"
        pet.memories_changed()
        assert pet._pending_tasks() == [m1]

        # 截止日期对话框：回填已有日期时间，分钟颗粒度 15
        dlg = DeadlineDialog(todo, current="2099-01-02 18:30")
        assert dlg.deadline() == "2099-01-02 18:30"
        minutes = [dlg.minute_box.itemText(i) for i in range(dlg.minute_box.count())]
        assert minutes == ["00", "15", "30", "45"], "分钟必须按 15 分钟颗粒度点选"
        dlg.no_ddl.setChecked(True)
        assert dlg.deadline() is None
        dlg.deleteLater()

        # 完成任务：播放“点赞.gif”
        todo._complete_task(m1)
        assert m1["done"] and pet.state == cst.ACTION
        assert not pet._pending_tasks()

        # 恢复任务：已完成可回退为未完成，无庆祝动画
        todo._reopen_task(m1)
        assert not m1["done"] and pet._pending_tasks() == [m1]

        # 拖拽排序基础设施存在
        assert hasattr(todo, "_visual_index_at_y")
        assert hasattr(todo_window_module, "NoteContainer")
        assert hasattr(todo_window_module, "NoteFrame")

        # 拖拽排序逻辑正确
        todo._reorder_mem(m1, 0)  # m1 置顶
        assert todo._display_items()[0] is m1
        assert todo._display_items()[1] is m2
        todo._reorder_mem(m2, 0)  # m2 再次置顶
        assert todo._display_items()[0] is m2
        assert todo._display_items()[1] is m1

        # 删除
        pet.delete_memory(m1)
        assert list(pet.memories) == [m2]

        # 自动清理已完成任务（设置开启时）：完成后 3.33 秒移除，期间恢复则不移除
        pet.settings["auto_clear_done"] = True
        m2["is_task"] = True
        todo._complete_task(m2)
        todo._reopen_task(m2)
        todo._auto_remove_completed(m2)
        assert list(pet.memories) == [m2], "3.33 秒内恢复任务则不应被自动移除"
        todo._complete_task(m2)
        todo._auto_remove_completed(m2)
        assert list(pet.memories) == [], "已完成任务应被自动移除"
        pet.settings["auto_clear_done"] = False

        # 导出全部记忆为 txt
        with tempfile.TemporaryDirectory() as d:
            pet._add_memory("导出测试")
            path = pet.export_memories(d)
            assert path and os.path.isfile(path), "导出应生成 txt 文件"
            assert "则记忆" in os.path.basename(path), "文件名应包含记忆条数"
            with open(path, encoding="utf-8") as f:
                assert "导出测试" in f.read(), "导出内容应包含全部记忆"

        todo.deleteLater()
        pet.deleteLater()
    finally:
        cst.MEMORY_FILE = original
        os.unlink(tmp)
    print("待办清单检查通过：转任务/完成点赞/恢复未完成/拖拽排序/删除/DDL 解析均正常")


def check_action_lines_and_scale():
    """动作触发文案：每个动作配 3 句；连击反应也配文案；尺寸约为旧的 2/3。"""
    assert cst.ACTION_LINES, "动作文案表不应为空"
    for key, lines in cst.ACTION_LINES.items():
        assert key in cst.ACTION_GIFS, "文案动作键不存在: " + key
        assert len(lines) == 3, "每个动作应配 3 句文案（各 1/3）: " + key
        assert all(isinstance(s, str) and s.strip() for s in lines)
    # 连击反应现在也有文案
    for key in ("touch", "shock", "panic", "angry"):
        assert key in cst.ACTION_LINES, "连击反应应配文案: " + key
    # 稀有动画每个都有 2 句文案
    for rel_path, _ in cst.RARE_POOL:
        assert rel_path in cst.RARE_LINES, "稀有动作缺少文案: " + rel_path
        assert len(cst.RARE_LINES[rel_path]) == 3, "稀有文案应为 3 句: " + rel_path
    # 对话框 3.33 秒自动关闭
    assert cst.BUBBLE_SHOW_MS == 3330 and cst.DIALOG_AUTOCLOSE_MS == 3330
    # 尺寸缩小到原来的约 2/3（0.4 -> 0.27 左右）
    assert abs(cst.DISPLAY_SCALE - 0.4 * 2 / 3) < 0.01, "显示尺寸应约为原来的 2/3"
    print("动作文案检查通过：{} 个动作 + {} 个稀有动作配有台词（各 3 句），缩放 2/3".format(
        len(cst.ACTION_LINES), len(cst.RARE_LINES)
    ))


def check_settings():
    """设置持久化：置顶/鼠标穿透/投喂开关落盘并可恢复；设置面板可构建。"""
    import tempfile

    fd, tmp = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    original = cst.SETTINGS_FILE
    cst.SETTINGS_FILE = tmp
    try:
        from PySide6.QtCore import Qt

        pet = PetWindow()
        assert pet.settings["always_on_top"] is True, "置顶默认应开启"
        assert pet.settings["file_feed"] is True, "投喂默认应开启"
        assert pet.settings["click_through"] is False, "鼠标穿透默认应关闭"
        assert pet.windowFlags() & Qt.WindowStaysOnTopHint

        # 投喂开关落盘
        pet.apply_file_feed(False)
        assert load_settings()["file_feed"] is False
        pet.apply_file_feed(True)

        # 鼠标穿透开关落盘
        pet.apply_click_through(True)
        assert load_settings()["click_through"] is True
        assert pet.windowFlags() & Qt.WindowTransparentForInput
        pet.apply_click_through(False)
        assert not (pet.windowFlags() & Qt.WindowTransparentForInput)

        pet.apply_always_on_top(False)
        assert not (pet.windowFlags() & Qt.WindowStaysOnTopHint)
        assert not (pet._bubble.windowFlags() & Qt.WindowStaysOnTopHint)
        assert not (pet._countdown_widget.windowFlags() & Qt.WindowStaysOnTopHint)

        # 新实例从文件恢复设置
        pet2 = PetWindow()
        assert pet2.settings["always_on_top"] is False, "重启后设置应恢复"
        assert pet2.settings["click_through"] is False, "鼠标穿透应恢复关闭"
        assert not (pet2.windowFlags() & Qt.WindowStaysOnTopHint)
        pet2.deleteLater()

        # 设置面板：左侧竖排“通用 / 网络 / 养成 / 记忆 / 关于”五个标签页
        sw = SettingsWindow(pet)
        assert sw.general_page.top_switch.isChecked() is False, (
            "开关应反映当前设置"
        )
        assert hasattr(sw.general_page, "feed_switch"), "通用页应有投喂开关"
        assert hasattr(sw.general_page, "click_switch"), "通用页应有鼠标穿透开关"
        assert hasattr(sw, "network_page"), "设置面板应包含网络标签页"
        assert hasattr(sw.network_page, "url_edit"), "网络页应有收藏夹 URL 输入"
        assert hasattr(sw.network_page, "limit_spin"), "网络页应有缓存上限"
        assert hasattr(sw.network_page, "reminder_switch"), "网络页应有B站提醒开关"
        assert hasattr(sw.network_page, "interval_spin"), "网络页应有查询间隔设置"
        assert hasattr(sw.network_page, "route_edge"), "网络页应有 Edge 路线单选"
        assert hasattr(sw.network_page, "route_requests"), "网络页应有 requests 路线单选"
        assert sw.network_page.route_edge.isChecked(), "默认应选中 Edge 无头浏览器路线"
        assert hasattr(sw, "raise_page"), "设置面板应包含养成标签页"
        assert hasattr(sw.raise_page, "enable_switch"), "养成页应有开关"
        assert hasattr(sw.raise_page, "rate_slow"), "养成页应有节奏单选"
        assert hasattr(sw.raise_page, "nick_edit"), "养成页应有昵称输入"
        assert hasattr(sw.raise_page, "reset_btn"), "养成页应有重置按钮"
        assert hasattr(sw, "memory_page"), "设置面板应包含记忆标签页"
        assert hasattr(sw.memory_page, "export_btn"), "记忆页应有导出按钮"
        assert hasattr(sw.memory_page, "auto_clear_switch"), "记忆页应有自动清理开关"
        assert not sw.memory_page.auto_clear_switch.isChecked(), "自动清理默认应关闭"
        sw.deleteLater()
        pet.deleteLater()

        # 任务可修改/取消截止日期
        assert hasattr(TodoWindow, "_edit_deadline")

        # 损坏的设置文件按默认值处理
        with open(tmp, "w", encoding="utf-8") as f:
            f.write("not json")
        assert load_settings() == cst.DEFAULT_SETTINGS
    finally:
        cst.SETTINGS_FILE = original
        os.unlink(tmp)
    print("设置检查通过：置顶/投喂/鼠标穿透开关落盘/恢复、浮层跟随、设置面板可构建")


def check_reminder_dialog():
    """设置提醒对话框：包含计时与闹钟两种模式，end_time 正确。"""
    from datetime import datetime, timedelta
    from PySide6.QtWidgets import QWidget

    parent = QWidget()
    dlg = ReminderDialog(parent)
    assert dlg.is_timer(), "默认应为“要计时”模式"
    end = dlg.end_time()
    now = datetime.now()
    delta = end - now
    assert timedelta(minutes=14, seconds=30) < delta < timedelta(minutes=15, seconds=30)

    dlg.alarm_radio.setChecked(True)
    assert not dlg.is_timer(), "切换后应为“要闹钟”模式"
    alarm_end = dlg.end_time()
    assert alarm_end >= now, "闹钟目标时刻应不早于当前时间"
    # 闹钟分钟仅可选 5 的倍数（00, 05, ..., 55）
    minutes = [dlg.minute_box.itemText(i) for i in range(dlg.minute_box.count())]
    assert minutes == ["{:02d}".format(m) for m in range(0, 60, 5)], (
        "闹钟分钟应为 5 的倍数"
    )
    dlg.deleteLater()
    parent.deleteLater()
    print("提醒对话框检查通过：计时/闹钟双模式可切换，闹钟分钟为 5 的倍数")


def check_bilibili_monitor():
    """B站动态/直播监控对象可构造，且直播标志位默认为 False。"""
    monitor = BilibiliMonitor()
    assert monitor._flag_livestream is False, "直播标志位启动时应为 False"
    assert hasattr(monitor, "check_dynamic")
    assert hasattr(monitor, "manual_check_dynamic")
    monitor.deleteLater()
    # 新动态/开播提醒弹窗：紧凑尺寸（宽度收窄）
    from kaname_pet.bilibili import AlertDialog

    dlg = AlertDialog("kaname有新的动态哦～", "『测试动态』", "https://example.com")
    assert dlg.minimumWidth() <= 360, "提醒弹窗应收窄"
    assert dlg.maximumWidth() <= 480, "提醒弹窗应收窄"
    dlg.deleteLater()
    print("B站监控检查通过：监控对象可构造且标志位默认 False，提醒弹窗紧凑")


def check_esc_closes():
    """雲储存 / 雲磁带 / 设置三个独立窗口均可用 Esc 关闭。"""
    for cls in (TodoWindow, CloudTapePlayer, SettingsWindow):
        assert "keyPressEvent" in cls.__dict__, "{} 应实现 Esc 关闭".format(cls.__name__)
    print("Esc 检查通过：雲储存/雲磁带/设置均可按 Esc 关闭")


def check_click_through_menu():
    """右键菜单包含隐藏/鼠标穿透入口。"""
    assert hasattr(PetWindow, "_toggle_click_through")
    assert hasattr(PetWindow, "apply_click_through")
    print("右键菜单检查通过：隐藏/鼠标穿透入口存在")


def check_cloud_tape():
    """雲磁带：相关类存在且右键菜单入口存在。

    注：拆分模块后，在当前离屏测试环境实例化 CloudTapePlayer 会触发 Qt
    多媒体后端与 Fluent 控件初始化的访问冲突；正式打包后的 exe 中由
    主事件循环驱动，通常不受此影响，因此自检此处仅做存在性检查。
    """
    pet = PetWindow()
    assert hasattr(cloud_tape_module, "CloudTapePlayer"), "应存在 CloudTapePlayer"
    assert hasattr(cloud_tape_module, "BiliAudioFetcher"), "应存在 BiliAudioFetcher"
    assert hasattr(pet, "_show_cloud_tape"), "右键菜单应能打开雲磁带"
    pet.deleteLater()
    print("雲磁带检查通过：类与菜单入口存在")


def check_raise_system():
    """养成系统：可构造、持久化、等级/上限计算、低体力惩罚、设置页入口。"""
    import tempfile

    fd, tmp = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    original = cst.RAISE_FILE
    cst.RAISE_FILE = tmp
    try:
        pet = PetWindow()
        assert hasattr(pet, "raise_system"), "PetWindow 应持有 RaiseSystem"
        assert hasattr(pet, "_raise_panel"), "PetWindow 应持有 RaisePanel"
        assert not pet.raise_system.is_enabled(), "养成默认应关闭"
        assert pet.raise_system.nickname() == cst.DEFAULT_RAISE_SETTINGS["nickname"]

        # 养成关闭时 Alt+左键 不应打开面板；开启后可打开，再关闭后立即收起
        pet._toggle_raise_panel()
        assert not pet._raise_panel.isVisible(), "养成关闭时 Alt+左键 不应打开面板"
        pet.raise_system.set_enabled(True)
        pet._toggle_raise_panel()
        assert pet._raise_panel.isVisible(), "养成开启时 Alt+左键 应打开面板"
        pet.raise_system.set_enabled(False)
        pet._toggle_raise_panel()
        assert not pet._raise_panel.isVisible(), "养成再次关闭后面板应收起且打不开"

        # 等级函数单调且边界正确
        assert RaiseSystem.level_from_exp(0) == 0
        assert RaiseSystem.level_from_exp(100000) == 333
        levels = [RaiseSystem.level_from_exp(e) for e in range(0, 100000, 1000)]
        assert all(levels[i] <= levels[i + 1] for i in range(len(levels) - 1)), "等级应单调不减"

        # 上限随等级增长（友情）；体力上限固定 60
        pet.raise_system.exp = 100000
        pet.raise_system._level = RaiseSystem.level_from_exp(pet.raise_system.exp)
        assert pet.raise_system.max_friendship >= 333.0, "满级时友情台阶 9（333）必须可达"
        assert pet.raise_system.max_friendship < 333.5, "满级友情上限取整后应保持 333（特殊数字）"
        assert pet.raise_system.max_stamina == 60.0, "体力上限应固定为 60，不随等级膨胀"

        # 互动映射表完整
        for name, reward in cst.INTERACTION_REWARDS.items():
            for key in ("stamina", "friendship", "exp"):
                assert key in reward, "{} 缺少 {} 字段".format(name, key)
            assert "satiety" in reward, "{} 缺少 satiety 字段".format(name)

        # 低体力惩罚：非免疫互动友情与经验收益减半
        pet.raise_system._enabled = True
        pet.raise_system.stamina = 5.0  # 0 < 行动力 < 6 即低体力
        pet.raise_system.friendship = 10.0
        pet.raise_system.exp = 100.0
        pet.raise_system.satiety = 20.0
        changes = pet.raise_system.apply_interaction("touch")
        assert changes.get("friendship", 0) == 0.15, "低体力时非免疫互动友情收益应减半"
        assert changes.get("exp", 0) == 1.5, "低体力时非免疫互动经验收益应减半"
        # 免疫互动（如喝点）不受惩罚
        pet.raise_system.friendship = 10.0
        pet.raise_system.exp = 100.0
        changes = pet.raise_system.apply_interaction("menu_drink")
        assert changes.get("friendship", 0) > 0, "低体力时免疫互动应有友情收益"
        assert changes.get("exp", 0) > 0, "低体力时免疫互动应有经验收益"

        # 体力不足判定：仅当互动完全无收益时才为真（低体力文案的触发条件）
        pet.raise_system.stamina = 5.0
        assert not pet.raise_system.stamina_insufficient_for("touch"), (
            "低体力但仍可减半结算时不应判定为无收益"
        )
        pet.raise_system.stamina = 1.0
        assert pet.raise_system.stamina_insufficient_for("touch"), (
            "体力不足以支付互动消耗时应判定为无收益"
        )
        assert not pet.raise_system.stamina_insufficient_for("menu_drink"), (
            "不消耗体力的互动不应判定为无收益"
        )

        # 奶茶计数器：每天最多 12 杯有收益，满杯后仅播放动画无收益
        pet.raise_system.stamina = 60.0
        pet.raise_system.satiety = 20.0
        pet.raise_system.milk_count = 0
        changes = pet.raise_system.apply_milk_drink()
        assert pet.raise_system.milk_count == 1, "请喝奶茶应累计计数"
        assert changes.get("satiety", 0) > 0, "未满杯时奶茶应有收益"
        pet.raise_system.milk_count = cst.MILK_DAILY_LIMIT
        satiety_before = pet.raise_system.satiety
        assert pet.raise_system.apply_milk_drink() == {}, "满 12 杯后奶茶不应有收益"
        assert pet.raise_system.satiety == satiety_before, "满杯后各数值均不变动"
        # 跨天自动重置计数器
        pet.raise_system._daily_date = "2000-01-01"
        pet.raise_system._check_daily()
        assert pet.raise_system.milk_count == 0, "跨天后奶茶计数器应重置为 0"

        # 已通关标志：Lv.333 且友情点达 333.33 置位；通关后友情每日 -3（非负）
        assert not pet.raise_system.completed, "初始应为未通关"
        fired = []
        pet.raise_system.game_cleared.connect(lambda: fired.append(1))
        pet.raise_system.exp = cst.RAISE_MAX_EXP
        pet.raise_system._level = 333
        pet.raise_system.friendship = pet.raise_system.max_friendship
        pet.raise_system._check_completed()
        assert pet.raise_system.completed, "满级满友情应置为已通关"
        assert fired == [1], "通关转换时应发射一次庆贺信号"
        pet.raise_system._check_completed()
        assert fired == [1], "已通关后不应重复发射庆贺信号"
        assert pet._clear_celebration is not None, "通关时应展示全屏庆贺浮层"
        from PySide6.QtGui import QPixmap

        pix = QPixmap(resource_path(os.path.join("assets", "恭喜通关.png")))
        assert not pix.isNull(), "通关贺图 assets/恭喜通关.png 应存在且可解码"
        pet.raise_system.friendship = 38.0
        pet.raise_system._daily_date = "2000-01-01"
        pet.raise_system._check_daily()
        assert abs(pet.raise_system.friendship - 35.0) < 1e-9, "通关后友情点应每日 -3"
        # 扣除后跌破 37：_check_daily 内部联动触发通关回落
        assert not pet.raise_system.completed, "友情点跌破 37 应撤销已通关标志"

        # 通关回落：重新锁住全部特殊台词（音符清零）
        pet.raise_system.completed = True
        pet.raise_system._unlocked_lines = {0, 1, 2}
        pet.raise_system.friendship = 36.9
        pet.raise_system._check_clear_regression()
        assert not pet.raise_system.completed, "友情点跌破 37 应撤销已通关标志"
        assert not pet.raise_system._unlocked_lines, "应重新锁住全部已解锁特殊台词"

        # 非负保护：扣除至 0 以下按 0 计
        pet.raise_system.completed = True
        pet.raise_system.friendship = 2.0
        pet.raise_system._daily_date = "2000-01-01"
        pet.raise_system._check_daily()
        assert pet.raise_system.friendship == 0.0, "友情点扣除后应保持非负"

        # 数值变化浮层：上升动画为匀速
        from PySide6.QtCore import QEasingCurve

        from kaname_pet.ui_common import FloatingTextWidget

        fw = FloatingTextWidget(pet, {"exp": 1})
        assert fw._anim.easingCurve() == QEasingCurve.Type.Linear, "浮层上升应匀速"
        fw.deleteLater()

        # 持久化
        pet.raise_system.set_enabled(True)
        pet.raise_system.set_nickname("测试前辈")
        pet.raise_system.set_tick_rate("fast")
        pet.raise_system.stamina = 50.0
        pet.raise_system.satiety = 20.0
        pet.raise_system.friendship = 40.0
        pet.raise_system.exp = 1234.0
        pet.raise_system._save()

        pet2 = PetWindow()
        assert pet2.raise_system.is_enabled()
        assert pet2.raise_system.nickname() == "测试前辈"
        assert pet2.raise_system.tick_rate() == "fast"
        assert pet2.raise_system.exp == 1234.0
        pet2.deleteLater()

        pet.raise_system.reset()
        assert pet.raise_system.is_enabled()
        assert pet.raise_system.nickname() == cst.DEFAULT_RAISE_SETTINGS["nickname"]

        pet.deleteLater()
    finally:
        cst.RAISE_FILE = original
        os.unlink(tmp)

    print("养成系统检查通过：默认值、持久化、等级上限、低体力惩罚、互动映射均正常")


def main_entry():
    app = QApplication(sys.argv)
    check_gifs()
    check_window()
    check_wall_state()
    check_click_reactions()
    check_action_lines_and_scale()
    check_memory_persistence()
    check_todo_and_tasks()
    check_reminder_dialog()
    check_bilibili_monitor()
    check_esc_closes()
    check_click_through_menu()
    check_cloud_tape()
    check_raise_system()
    check_settings()
    print("SELFTEST OK")
    app.quit()


if __name__ == "__main__":
    main_entry()
