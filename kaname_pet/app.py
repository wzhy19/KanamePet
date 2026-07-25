# -*- coding: utf-8 -*-
"""应用程序入口：组装主窗口、托盘、B站监控与 F5 监听。"""

import os
import sys
import threading

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QIcon, QPixmap
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from qfluentwidgets import Action, FluentIcon, RoundMenu, setThemeColor

from .bilibili import BilibiliMonitor
from .constants import ACTION_GIFS, APP_NAME
from .pet_window import PetWindow
from .utils import install_crash_log, resource_path

try:
    import requests
except ImportError:  # 兜底：缺少依赖时禁用B站动态/直播提醒
    requests = None

try:
    from selenium import webdriver
    from webdriver_manager.microsoft import EdgeChromiumDriverManager
except ImportError:
    webdriver = None
    EdgeChromiumDriverManager = None

def start_f5_listener(window):
    try:
        from pynput import keyboard
    except ImportError:
        return None

    def on_press(key):
        if key == keyboard.Key.f5:
            window.f5_pressed.emit()

    listener = keyboard.Listener(on_press=on_press)
    listener.daemon = True
    listener.start()
    return listener


# ---------------------------------------------------------------------------
# 入口：主窗口 + 系统托盘
# ---------------------------------------------------------------------------
def main():
    install_crash_log()
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName(APP_NAME)
    setThemeColor("#96B5DD", save=False)

    window = PetWindow()

    # 启动时默认位于屏幕右下角（不贴边隐藏）
    screen = QGuiApplication.primaryScreen()
    if screen is not None:
        avail = screen.availableGeometry()
        window.move(
            avail.right() - window.width() - 40,
            avail.bottom() - window.height() - 40,
        )

    # 托盘图标：取“戳戳.gif”首帧
    icon_pix = QPixmap(resource_path(os.path.join("assets", ACTION_GIFS["idle_day"])))
    icon = QIcon(
        icon_pix.scaled(32, 32, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    )
    window.setWindowIcon(icon)

    tray = QSystemTrayIcon(icon, app)
    tray.setToolTip(APP_NAME)
    tray_menu = RoundMenu(parent=window)

    tray_menu.addAction(Action(
        FluentIcon.VIEW, "显示",
        triggered=lambda: (window.show(), window.raise_())))
    tray_menu.addAction(Action(
        FluentIcon.SETTING, "设置", triggered=window.show_settings))
    tray_menu.addAction(Action(
        FluentIcon.CLOSE, "退出", triggered=app.quit))

    tray.setContextMenu(tray_menu)
    tray.show()
    window.tray = tray

    # B站动态 / 直播提醒后台线程
    monitor = BilibiliMonitor(window)
    window.set_monitor(monitor)
    if requests is not None or webdriver is not None:
        thread = threading.Thread(target=monitor.run, daemon=True)
        thread.start()
        app.aboutToQuit.connect(monitor.stop)

    start_f5_listener(window)

    window.show()
    sys.exit(app.exec())

