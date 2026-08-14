# -*- coding: utf-8 -*-
"""设置面板 - 左侧竖排“通用 / 网络 / 养成 / 记忆 / 关于”标签页"""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import (
    BodyLabel,
    CaptionLabel,
    FluentIcon,
    FluentWindow,
    LineEdit,
    MessageBox,
    PushButton,
    RadioButton,
    SimpleCardWidget,
    SmoothScrollArea,
    SpinBox,
    StrongBodyLabel,
    SwitchButton,
    TitleLabel,
)

from .constants import (
    APP_DATE,
    APP_NAME,
    APP_VERSION,
    DEFAULT_SETTINGS,
    RAISE_TICK_RATES,
)
from .ui_common import _apply_material
from .utils import save_settings

# ---------------------------------------------------------------------------
# 设置面板 (Fluent)  - 左侧竖排“通用 / 关于”标签页, 入口在系统托盘菜单
# ---------------------------------------------------------------------------
class GeneralPage(QWidget):
    """通用设置 - 桌宠始终置顶、开机自动启动"""

    def __init__(self, pet, parent=None):
        super().__init__(parent)
        self.setObjectName("general")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(14)
        layout.addWidget(TitleLabel("通用", self))

        top_card = SimpleCardWidget(self)
        top_row = QHBoxLayout(top_card)
        top_row.setContentsMargins(16, 12, 16, 12)
        top_row.addWidget(BodyLabel("始终置顶", top_card))
        top_row.addStretch(1)
        self.top_switch = SwitchButton(top_card)
        self.top_switch.setOnText("开")
        self.top_switch.setOffText("关")
        self.top_switch.setChecked(pet.settings.get("always_on_top", True))
        self.top_switch.checkedChanged.connect(pet.apply_always_on_top)
        top_row.addWidget(self.top_switch)
        layout.addWidget(top_card)

        start_card = SimpleCardWidget(self)
        start_row = QHBoxLayout(start_card)
        start_row.setContentsMargins(16, 12, 16, 12)
        start_row.addWidget(BodyLabel("开机自启", start_card))
        start_row.addStretch(1)
        self.start_switch = SwitchButton(start_card)
        self.start_switch.setOnText("开")
        self.start_switch.setOffText("关")
        self.start_switch.setChecked(pet.settings.get("auto_start", False))
        self.start_switch.checkedChanged.connect(pet.apply_auto_start)
        start_row.addWidget(self.start_switch)
        layout.addWidget(start_card)

        feed_card = SimpleCardWidget(self)
        feed_row = QHBoxLayout(feed_card)
        feed_row.setContentsMargins(16, 12, 16, 12)
        feed_row.addWidget(BodyLabel("投喂文件 (删除至回收站) ", feed_card))
        feed_row.addStretch(1)
        self.feed_switch = SwitchButton(feed_card)
        self.feed_switch.setOnText("开")
        self.feed_switch.setOffText("关")
        self.feed_switch.setChecked(pet.settings.get("file_feed", True))
        self.feed_switch.checkedChanged.connect(pet.apply_file_feed)
        feed_row.addWidget(self.feed_switch)
        layout.addWidget(feed_card)

        click_card = SimpleCardWidget(self)
        click_row = QHBoxLayout(click_card)
        click_row.setContentsMargins(16, 12, 16, 12)
        click_row.addWidget(BodyLabel("鼠标穿透", click_card))
        click_row.addStretch(1)
        self.click_switch = SwitchButton(click_card)
        self.click_switch.setOnText("开")
        self.click_switch.setOffText("关")
        self.click_switch.setChecked(pet.settings.get("click_through", False))
        self.click_switch.checkedChanged.connect(pet.apply_click_through)
        click_row.addWidget(self.click_switch)
        layout.addWidget(click_card)

        layout.addStretch(1)


class RaisePage(QWidget):
    """养成系统设置：总开关、节奏、昵称、重置。"""

    def __init__(self, pet, parent=None):
        super().__init__(parent)
        self.setObjectName("raise")
        self.pet = pet
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(14)
        layout.addWidget(TitleLabel("养成", self))

        # 总开关
        enable_card = SimpleCardWidget(self)
        enable_row = QHBoxLayout(enable_card)
        enable_row.setContentsMargins(16, 12, 16, 12)
        enable_row.addWidget(BodyLabel("养成玩法", enable_card))
        enable_row.addStretch(1)
        self.enable_switch = SwitchButton(enable_card)
        self.enable_switch.setOnText("开")
        self.enable_switch.setOffText("关")
        self.enable_switch.setChecked(pet.raise_system.is_enabled())
        self.enable_switch.checkedChanged.connect(self._on_enable_changed)
        enable_row.addWidget(self.enable_switch)
        layout.addWidget(enable_card)

        # 节奏档位（养成关闭时隐藏）：三选一控件靠最右侧
        self.rate_card = SimpleCardWidget(self)
        rate_layout = QHBoxLayout(self.rate_card)
        rate_layout.setContentsMargins(16, 12, 16, 12)
        rate_layout.setSpacing(12)
        rate_layout.addWidget(BodyLabel("养成节奏", self.rate_card))
        rate_layout.addStretch(1)
        self.rate_group = QButtonGroup(self.rate_card)
        self.rate_slow = RadioButton("缓慢", self.rate_card)
        self.rate_medium = RadioButton("适中", self.rate_card)
        self.rate_fast = RadioButton("极速", self.rate_card)
        self.rate_group.addButton(self.rate_slow)
        self.rate_group.addButton(self.rate_medium)
        self.rate_group.addButton(self.rate_fast)
        self.rate_group.setExclusive(True)
        rate = pet.raise_system.tick_rate()
        if rate == "fast":
            self.rate_fast.setChecked(True)
        elif rate == "medium":
            self.rate_medium.setChecked(True)
        else:
            self.rate_slow.setChecked(True)
        self.rate_slow.toggled.connect(self._on_rate_changed)
        self.rate_medium.toggled.connect(self._on_rate_changed)
        self.rate_fast.toggled.connect(self._on_rate_changed)
        rate_layout.addWidget(self.rate_slow)
        rate_layout.addWidget(self.rate_medium)
        rate_layout.addWidget(self.rate_fast)
        layout.addWidget(self.rate_card)

        # 昵称（养成关闭时隐藏）：标签与输入框同一行
        self.nick_card = SimpleCardWidget(self)
        nick_layout = QHBoxLayout(self.nick_card)
        nick_layout.setContentsMargins(16, 12, 16, 12)
        nick_layout.setSpacing(8)
        nick_layout.addWidget(BodyLabel("要如何称呼你？", self.nick_card))
        self.nick_edit = LineEdit(self.nick_card)
        self.nick_edit.setText(pet.raise_system.nickname())
        self.nick_edit.setMaxLength(16)
        self.nick_edit.textChanged.connect(self._on_nick_changed)
        nick_layout.addWidget(self.nick_edit, 1)
        layout.addWidget(self.nick_card)

        # 重置（始终可见可点）
        reset_card = SimpleCardWidget(self)
        reset_layout = QHBoxLayout(reset_card)
        reset_layout.setContentsMargins(16, 12, 16, 12)
        reset_layout.addWidget(BodyLabel("重置养成数据", reset_card))
        reset_layout.addStretch(1)
        self.reset_btn = PushButton("重置", reset_card)
        self.reset_btn.setStyleSheet(
            "QPushButton { background-color: #FCC5D6; color: #666666; border: none; border-radius: 5px; padding: 5px 16px; }"
        )
        self.reset_btn.clicked.connect(self._on_reset)
        reset_layout.addWidget(self.reset_btn)
        layout.addWidget(reset_card)

        layout.addStretch(1)

        # 初始状态同步
        self._sync_controls_visibility()

    def _on_enable_changed(self):
        enabled = self.enable_switch.isChecked()
        self.pet.raise_system.set_enabled(enabled)
        self._sync_controls_visibility()
        if enabled:
            if self.pet._raise_panel.isVisible():
                self.pet._raise_panel.refresh(self.pet.raise_system.get_panel_data())
        else:
            # 养成关闭是全局的：立即收起养成面板
            self.pet._raise_panel.hide()

    def _sync_controls_visibility(self):
        """养成总开关关闭时隐藏节奏与昵称卡片；重置始终可见。"""
        enabled = self.enable_switch.isChecked()
        self.rate_card.setVisible(enabled)
        self.nick_card.setVisible(enabled)

    def _on_rate_changed(self):
        if self.rate_slow.isChecked():
            rate = "slow"
        elif self.rate_medium.isChecked():
            rate = "medium"
        else:
            rate = "fast"
        self.pet.raise_system.set_tick_rate(rate)
        if self.pet._raise_panel.isVisible():
            self.pet._raise_panel.refresh(self.pet.raise_system.get_panel_data())

    def _on_nick_changed(self):
        self.pet.raise_system.set_nickname(self.nick_edit.text())
        if self.pet._raise_panel.isVisible():
            self.pet._raise_panel.refresh(self.pet.raise_system.get_panel_data())

    def _on_reset(self):
        box = MessageBox(
            "重置养成数据",
            "你确定要舍弃所有记录并重新来过？",
            self,
        )
        box.yesButton.setText("重置")
        box.cancelButton.setText("取消")
        QTimer.singleShot(3330, box.reject)
        if box.exec() == QDialog.Accepted:
            self.pet.raise_system.reset()
            self.enable_switch.setChecked(self.pet.raise_system.is_enabled())
            rate = self.pet.raise_system.tick_rate()
            if rate == "fast":
                self.rate_fast.setChecked(True)
            elif rate == "medium":
                self.rate_medium.setChecked(True)
            else:
                self.rate_slow.setChecked(True)
            self.nick_edit.setText(self.pet.raise_system.nickname())
            if self.pet._raise_panel.isVisible():
                self.pet._raise_panel.refresh(self.pet.raise_system.get_panel_data())
        box.deleteLater()


class MemoryPage(QWidget):
    """记忆设置 - 雲储存导出与已完成任务自动清理"""

    def __init__(self, pet, parent=None):
        super().__init__(parent)
        self.setObjectName("memory")
        self.pet = pet
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(14)
        layout.addWidget(TitleLabel("记忆", self))

        export_card = SimpleCardWidget(self)
        export_row = QHBoxLayout(export_card)
        export_row.setContentsMargins(16, 12, 16, 12)
        export_row.addWidget(
            BodyLabel("将全部记忆导出", export_card)
        )
        export_row.addStretch(1)
        self.export_btn = PushButton("导出", export_card)
        self.export_btn.clicked.connect(self._on_export)
        export_row.addWidget(self.export_btn)
        layout.addWidget(export_card)

        clear_card = SimpleCardWidget(self)
        clear_row = QHBoxLayout(clear_card)
        clear_row.setContentsMargins(16, 12, 16, 12)
        clear_row.addWidget(
            BodyLabel("完成任务 3.33 秒后自动移除", clear_card)
        )
        clear_row.addStretch(1)
        self.auto_clear_switch = SwitchButton(clear_card)
        self.auto_clear_switch.setOnText("开")
        self.auto_clear_switch.setOffText("关")
        self.auto_clear_switch.setChecked(pet.settings.get("auto_clear_done", False))
        self.auto_clear_switch.checkedChanged.connect(pet.apply_auto_clear_done)
        clear_row.addWidget(self.auto_clear_switch)
        layout.addWidget(clear_card)

        note = CaptionLabel(
            "雲储存可容纳最多 333 条记忆，请适时导出以免回忆丢失", self
        )
        note.setStyleSheet("color: #888888;")
        layout.addWidget(note)

        layout.addStretch(1)

    def _on_export(self):
        import os

        try:
            path = self.pet.export_memories()
        except Exception:
            path = False  # 写盘失败
        if path is None:
            box = MessageBox("导出雲储存", "现在还没有任何记忆可导出。", self)
        elif path is False:
            box = MessageBox("导出雲储存", "导出失败，请查看日志。", self)
        else:
            box = MessageBox(
                "导出雲储存",
                "已导出到桌面：\n{}".format(os.path.basename(path)),
                self,
            )
        box.hideCancelButton()
        QTimer.singleShot(3330, box.reject)
        box.exec()
        box.deleteLater()


class AboutPage(QWidget):
    """关于 - 版本、日期、制作信息与功能描述"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("about")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(8)
        layout.addWidget(TitleLabel(APP_NAME, self))
        layout.addWidget(
            StrongBodyLabel(
                "v{} · 更新于 {}".format(APP_VERSION, APP_DATE), self
            )
        )
        layout.addSpacing(8)
        desc_lines = [
            "功能描述",
            "· 雲储存 - 右键桌宠, 在雲储存查看记忆/设定任务/总览DDL/右键复制",
            "· 雲磁带 - 右键桌宠, 在雲磁带收听三雲要的歌切等 (可在设置更改来源) ",
            "· 养成玩法 - 陪伴和照顾桌宠, 提升友情, 解锁隐藏台词 (可在设置中关闭)",
            "· 养成面板 - 按住Alt键点击桌宠, 可查看养成进度, 再次操作即收起面板",
            "· 定时提醒 - 右键桌宠, 可设置提醒, 创建要计时/要闹钟",
            "· B站提醒 - 自动检测要的新动态与开播 (可在设置关闭) ; 中键点桌宠可主动发起查询",
            "· 点击互动 - 左键单击/双击/连续单击桌宠, 产生不同反应",
            "· 悬停互动 - 鼠标在桌宠上停留片刻, 概率触发特定动作",
            "· 滚轮互动 - 在桌宠上滚动滚轮, 请要喝奶茶, 或为要应援",
            "· 边缘停靠 - 把桌宠拖到屏幕四边, 她会藏在墙后或躲进纸箱",
            "· 投喂文件 - 拖动文件到桌宠上释放, 投喂桌宠 (可在设置关闭) ",
            "· 存入记忆 - 拖动文本到桌宠上释放, 将其存入雲储存",
            "· 创造记忆 - 右键桌宠, 可创造新的记忆, 存入雲储存",
            "· 便捷截图 - 右键桌宠选择截图, 可调出系统截图并保存到剪贴板",
            "· 歌单跳转 - 按住Ctrl键点击桌宠, 可跳转到网易云音乐歌单『kaname』",
            "· 系统托盘 - 右键托盘图标可弹出菜单 (显示/设置/退出) ",
            "· 隐藏桌宠 - 右键桌宠, 可选择隐藏桌宠",
            "· 鼠标穿透 - 右键桌宠, 可选择鼠标穿透, 桌宠不再响应鼠标; 在设置中恢复",
            "· 刷新动作 - 按下F5键, 当电脑刷新的同时, 桌宠来帮忙擦下屏幕",
            "· 放置动作 - 如果不理桌宠, 桌宠有概率自行尝试互动",
        ]
        # 功能描述放入可滚动区域, 避免长文本过度占用关于页空间
        desc = BodyLabel("\n".join(desc_lines), self)
        desc.setWordWrap(True)
        # 深色模式下滚动区有一定概率出现黑底, 强制使用浅色背景+深色文字
        # 保证功能描述始终可读
        desc.setStyleSheet("color: #1A1A1A; background-color: transparent;")
        desc_container = QWidget(self)
        desc_container.setStyleSheet("background-color: #F9F9F9; border: none;")
        desc_layout = QVBoxLayout(desc_container)
        desc_layout.setContentsMargins(0, 0, 0, 0)
        desc_layout.addWidget(desc)

        scroll = SmoothScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setWidget(desc_container)
        scroll.setMaximumHeight(233)
        scroll.setFrameShape(SmoothScrollArea.NoFrame)
        scroll.viewport().setStyleSheet("background-color: #F9F9F9; border: none;")
        layout.addWidget(scroll)

        layout.addSpacing(8)
        layout.addWidget(
            CaptionLabel(
                "制作雲记忆：零赫兹0Hz、是v_flower捏、Rakka647、落单末格、豆苗哒诺哒、春眠、Sakulaigii",
                self,
            )
        )
        layout.addWidget(CaptionLabel("GIF版权归画师 @春也Haruya 所有", self))
        layout.addWidget(CaptionLabel("网易云音乐歌单创建者 @雨械", self))
        layout.addStretch(1)


class NetworkPage(QWidget):
    """网络设置 - 新动态/开播提醒与雲磁带来源/缓存"""

    DEFAULT_FAV_URL = DEFAULT_SETTINGS["cloud_tape_fav_url"]

    def __init__(self, pet, parent=None):
        super().__init__(parent)
        self.setObjectName("network")
        self.pet = pet
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(14)

        # 动态 / 开播提醒
        layout.addWidget(TitleLabel("动态 / 开播提醒", self))
        reminder_card = SimpleCardWidget(self)
        reminder_layout = QVBoxLayout(reminder_card)
        reminder_layout.setContentsMargins(16, 12, 16, 12)
        reminder_layout.setSpacing(10)

        switch_row = QHBoxLayout()
        switch_row.addWidget(BodyLabel("后台自动查询", reminder_card))
        switch_row.addStretch(1)
        self.reminder_switch = SwitchButton(reminder_card)
        self.reminder_switch.setOnText("开")
        self.reminder_switch.setOffText("关")
        self.reminder_switch.setChecked(pet.settings.get("bilibili_reminder", True))
        self.reminder_switch.checkedChanged.connect(self._on_reminder_toggled)
        switch_row.addWidget(self.reminder_switch)
        reminder_layout.addLayout(switch_row)

        self.interval_row = QHBoxLayout()
        self.interval_row.addWidget(BodyLabel("非高峰查询间隔 (分钟) ", reminder_card))
        self.interval_row.addStretch(1)
        self.interval_spin = SpinBox(reminder_card)
        self.interval_spin.setRange(1, 60)
        self.interval_spin.setValue(pet.settings.get("bilibili_poll_interval_min", 10))
        self.interval_spin.valueChanged.connect(self._save_reminder)
        self.interval_row.addWidget(self.interval_spin)
        reminder_layout.addLayout(self.interval_row)

        route_row = QHBoxLayout()
        route_row.addWidget(BodyLabel("动态查询技术路线", reminder_card))
        route_row.addStretch(1)
        self.route_group = QButtonGroup(reminder_card)
        self.route_edge = RadioButton("Edge 无头浏览器", reminder_card)
        self.route_chrome = RadioButton("Chrome 无头浏览器", reminder_card)
        self.route_requests = RadioButton("requests/WBI 接口", reminder_card)
        self.route_group.addButton(self.route_edge)
        self.route_group.addButton(self.route_chrome)
        self.route_group.addButton(self.route_requests)
        self.route_group.setExclusive(True)
        current_route = pet.settings.get("bilibili_route", "edge")
        if current_route == "chrome":
            self.route_chrome.setChecked(True)
        elif current_route == "requests":
            self.route_requests.setChecked(True)
        else:
            self.route_edge.setChecked(True)
        self.route_edge.toggled.connect(self._save_route)
        self.route_chrome.toggled.connect(self._save_route)
        self.route_requests.toggled.connect(self._save_route)
        route_row.addWidget(self.route_edge)
        route_row.addWidget(self.route_chrome)
        route_row.addWidget(self.route_requests)
        reminder_layout.addLayout(route_row)
        layout.addWidget(reminder_card)

        # 雲磁带
        layout.addWidget(TitleLabel("雲磁带", self))
        url_card = SimpleCardWidget(self)
        url_layout = QVBoxLayout(url_card)
        url_layout.setContentsMargins(16, 12, 16, 12)
        url_layout.setSpacing(8)

        url_layout.addWidget(BodyLabel("歌切收藏夹URL 或 歌切合集URL", url_card))

        self.url_edit = LineEdit(url_card)
        self.url_edit.setText(pet.settings.get("cloud_tape_fav_url", ""))
        self.url_edit.setPlaceholderText(
            "https://space.bilibili.com/.../favlist?fid=... 或 .../lists/...?type=season"
        )
        url_layout.addWidget(self.url_edit)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        self.default_btn = PushButton("恢复默认", url_card)
        self.default_btn.clicked.connect(self._restore_default_url)
        btn_row.addWidget(self.default_btn)
        self.apply_btn = PushButton("应用自定义", url_card)
        self.apply_btn.clicked.connect(self._apply_url)
        btn_row.addWidget(self.apply_btn)
        self.clear_btn = PushButton("清空", url_card)
        self.clear_btn.clicked.connect(self._clear_url)
        btn_row.addWidget(self.clear_btn)
        url_layout.addLayout(btn_row)
        layout.addWidget(url_card)

        note = CaptionLabel(
            "请确保填入的收藏夹处于公开状态 (播放器无法访问私密收藏夹) ", self
        )
        note.setStyleSheet("color: #888888;")
        layout.addWidget(note)

        limit_card = SimpleCardWidget(self)
        limit_row = QHBoxLayout(limit_card)
        limit_row.setContentsMargins(16, 12, 16, 12)
        limit_row.addWidget(BodyLabel("本地缓存数量上限", limit_card))
        limit_row.addStretch(1)
        self.limit_spin = SpinBox(limit_card)
        self.limit_spin.setRange(1, 50)
        self.limit_spin.setValue(pet.settings.get("cloud_tape_cache_limit", 5))
        self.limit_spin.valueChanged.connect(self._save_cloud_tape)
        limit_row.addWidget(self.limit_spin)
        layout.addWidget(limit_card)

        # 按当前设置同步间隔行可见性
        self._on_reminder_toggled()

        layout.addStretch(1)

    def _on_reminder_toggled(self):
        """后台自动查询开关切换 - 保存设置并同步非高峰间隔行的可见性"""
        self._save_reminder()
        on = self.reminder_switch.isChecked()
        # 隐藏/显示整行; 同时禁用输入框作为二次保护
        self.interval_row.setEnabled(on)
        # 通过父控件可见性实现整行隐藏 (QLayout 本身无 setVisible, 操作其管理的父卡片内占位) 
        for i in range(self.interval_row.count()):
            item = self.interval_row.itemAt(i)
            if item and item.widget():
                item.widget().setVisible(on)

    def _save_reminder(self):
        self.pet.settings["bilibili_reminder"] = self.reminder_switch.isChecked()
        self.pet.settings["bilibili_poll_interval_min"] = self.interval_spin.value()
        save_settings(self.pet.settings)

    def _save_route(self):
        if self.route_chrome.isChecked():
            route = "chrome"
        elif self.route_requests.isChecked():
            route = "requests"
        else:
            route = "edge"
        if self.pet.settings.get("bilibili_route", "edge") == route:
            return
        self.pet.settings["bilibili_route"] = route
        save_settings(self.pet.settings)
        self.pet.reset_bilibili_client()

    def _apply_url(self):
        self._save_cloud_tape()

    def _restore_default_url(self):
        self.url_edit.setText(self.DEFAULT_FAV_URL)
        self._save_cloud_tape()

    def _clear_url(self):
        self.url_edit.setText("")
        self._save_cloud_tape()

    def _save_cloud_tape(self):
        self.pet.settings["cloud_tape_fav_url"] = self.url_edit.text().strip()
        self.pet.settings["cloud_tape_cache_limit"] = self.limit_spin.value()
        save_settings(self.pet.settings)
        if self.pet._cloud_tape is not None:
            self.pet._cloud_tape._fetcher.set_fav_url(
                self.pet.settings["cloud_tape_fav_url"]
            )
            self.pet._cloud_tape._fetcher.set_cache_limit(
                self.pet.settings["cloud_tape_cache_limit"]
            )


class SettingsWindow(FluentWindow):
    """设置面板 - 左侧竖排标签页导航"""

    def __init__(self, pet):
        super().__init__()
        self.setWindowTitle("设置")
        if not pet.windowIcon().isNull():
            self.setWindowIcon(pet.windowIcon())
        self.resize(720, 420)
        self.general_page = GeneralPage(pet, self)
        self.network_page = NetworkPage(pet, self)
        self.raise_page = RaisePage(pet, self)
        self.memory_page = MemoryPage(pet, self)
        self.about_page = AboutPage(self)
        self.addSubInterface(self.general_page, FluentIcon.SETTING, "通用")
        self.addSubInterface(
            self.network_page, FluentIcon.GLOBE, "网络"
        )
        self.addSubInterface(self.raise_page, FluentIcon.HEART, "养成")
        self.addSubInterface(self.memory_page, FluentIcon.SAVE, "记忆")
        self.addSubInterface(self.about_page, FluentIcon.INFO, "关于")
        _apply_material(self)

    def keyPressEvent(self, event):
        # Esc 关闭设置面板
        if event.key() == Qt.Key_Escape:
            self.close()
            return
        super().keyPressEvent(event)

