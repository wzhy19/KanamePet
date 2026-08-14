# -*- coding: utf-8 -*-
"""通用工具：资源路径、日志、设置持久化、开机启动、截止日期解析。"""

import faulthandler
import json
import os
import subprocess
import sys
import traceback
import webbrowser
from datetime import datetime

from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QPolygonF

from . import constants as cst
from .constants import APP_NAME

try:
    import winreg
except ImportError:  # 非 Windows 环境无法提供开机启动
    winreg = None

def resource_path(rel):
    """打包后从 sys._MEIPASS 读取资源，开发时从项目根目录读取。"""
    base = getattr(sys, "_MEIPASS", None)
    if base is None:
        # 当前位于 kaname_pet/utils.py，项目根目录为其父目录
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


def _next_track_icon(size=20, color="#000000"):
    """下一首歌符号 ▶|"""
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(QColor(color))
    painter.setPen(Qt.NoPen)
    scale = size / 16.0
    bar_w = max(1, round(1.8 * scale))
    painter.drawRect(
        round(11.5 * scale), round(3 * scale), bar_w, round(10 * scale)
    )
    tri = QPolygonF(
        [
            QPointF(2 * scale, 3 * scale),
            QPointF(10 * scale, 8 * scale),
            QPointF(2 * scale, 13 * scale),
        ]
    )
    painter.drawPolygon(tri)
    painter.end()
    return QIcon(pix)


def _colored_icon(fluent_icon, color, size=16):
    """将 FluentIcon 图标重绘为指定颜色（保留 alpha，用于主题色按钮图标）。"""
    source = fluent_icon.icon().pixmap(size, size)
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    painter.drawPixmap(0, 0, source)
    painter.setCompositionMode(QPainter.CompositionMode_SourceIn)
    painter.fillRect(pix.rect(), QColor(color))
    painter.end()
    return QIcon(pix)


def _darker_color(hex_color, factor=0.55):
    """根据底色返回一个明显更深但仍带底色调的颜色（hex 字符串）。"""
    c = QColor(hex_color)
    h, s, l, _ = c.getHslF()
    # 调暗亮度，同时稍微提升饱和度避免发灰
    l = max(0.0, l * factor)
    s = min(1.0, s * 1.15)
    c.setHslF(h, s, l)
    return c.name()


def install_crash_log():
    """--windowed 下没有控制台，把未捕获异常与致命错误写入日志文件，
    方便测试用户反馈问题。日志位于 %LOCALAPPDATA%/KanamePet/crash.log。"""
    try:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        if sys.platform.startswith("win"):
            log_dir = os.path.join(base, "KanamePet")
        else:
            log_dir = os.path.join(base, ".kanamepet")
        os.makedirs(log_dir, exist_ok=True)
        log_path = os.path.join(log_dir, "crash.log")
        faulthandler.enable(open(log_path, "a", encoding="utf-8"))

        def hook(exc_type, exc, tb):
            try:
                with open(log_path, "a", encoding="utf-8") as f:
                    f.write("\n=== {} ===\n".format(datetime.now()))
                    traceback.print_exception(exc_type, exc, tb, file=f)
            except Exception:
                pass

        sys.excepthook = hook
    except Exception:
        pass


def _log_error(text):
    """非致命异常（如移入回收站失败）追加到 crash.log，避免静默吞错。"""
    try:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        if sys.platform.startswith("win"):
            log_path = os.path.join(base, "KanamePet", "crash.log")
        else:
            log_path = os.path.join(base, ".kanamepet", "crash.log")
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write("\n=== {} ===\n{}\n".format(datetime.now(), text))
    except Exception:
        pass


def _log_info(text):
    """普通运行信息追加到 crash.log，便于测试阶段观察后台行为。"""
    try:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        if sys.platform.startswith("win"):
            log_path = os.path.join(base, "KanamePet", "crash.log")
        else:
            log_path = os.path.join(base, ".kanamepet", "crash.log")
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write("\n[INFO {}] {}\n".format(datetime.now(), text))
    except Exception:
        pass


def parse_deadline(s):
    """解析截止日期时间字符串，返回 datetime；无法解析时返回 None。

    当前格式为 "YYYY-MM-DD HH:MM"；兼容 v0.2.8 及更早的纯日期格式
    "YYYY-MM-DD"（按当天 23:59 计，保留“当天截止”的语义）。
    """
    if not s:
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%d %H:%M")
    except ValueError:
        pass
    try:
        return datetime.strptime(s, "%Y-%m-%d").replace(hour=23, minute=59)
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# 设置持久化与开机启动
# ---------------------------------------------------------------------------
def load_settings():
    """读取设置文件；缺失或损坏时回落到默认值。"""
    settings = dict(cst.DEFAULT_SETTINGS)
    try:
        with open(cst.SETTINGS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            for key in cst.DEFAULT_SETTINGS:
                if key not in data:
                    continue
                default = cst.DEFAULT_SETTINGS[key]
                value = data[key]
                if isinstance(default, bool):
                    settings[key] = bool(value)
                elif isinstance(default, int):
                    settings[key] = int(value)
                elif isinstance(default, str):
                    settings[key] = str(value)
                else:
                    settings[key] = value
    except Exception:
        pass
    return settings


def save_settings(settings):
    """设置落盘；失败只记日志，返回是否成功。"""
    try:
        with open(cst.SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(settings, f, ensure_ascii=False)
        return True
    except Exception:
        _log_error(traceback.format_exc())
        return False


def set_win_topmost(hwnd, topmost=True):
    """使用 Windows SetWindowPos 强制置顶/取消置顶，作为 Qt WindowStaysOnTopHint 的兜底。"""
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        HWND_TOPMOST = -1
        HWND_NOTOPMOST = -2
        SWP_NOSIZE = 0x0001
        SWP_NOMOVE = 0x0002
        ctypes.windll.user32.SetWindowPos(
            hwnd,
            HWND_TOPMOST if topmost else HWND_NOTOPMOST,
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE,
        )
        return True
    except Exception:
        return False


def _autostart_command():
    """开机启动命令行：打包后指向 exe，开发时指向 pythonw + 脚本。"""
    if getattr(sys, "frozen", False):
        return '"{}"'.format(sys.executable)
    elif"__compiled__" in globals():
        return '"{}"'.format(os.path.abspath(sys.argv[0]))
    exe = sys.executable
    current_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(current_dir)
    if sys.platform.startswith("win"):
        pythonw = os.path.join(os.path.dirname(exe), "pythonw.exe")
        if os.path.isfile(pythonw):
            exe = pythonw
    else:
        pass
    return '"{}" "{}"'.format(exe, os.path.join(project_root, "main.py"))


def set_auto_start(enabled):
    if sys.platform.startswith("win"):
        return _set_windows_auto_start(enabled)
    elif sys.platform.startswith("linux"):
        return _set_linux_auto_start(enabled)
    return False

def _set_windows_auto_start(enabled):
    """写入/删除 HKCU Run 键实现开机启动，返回是否成功。"""
    if winreg is None:
        return False
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0,
            winreg.KEY_SET_VALUE,
        )
        try:
            if enabled:
                winreg.SetValueEx(
                    key, APP_NAME, 0, winreg.REG_SZ, _autostart_command()
                )
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
        finally:
            winreg.CloseKey(key)
        return True
    except Exception:
        _log_error(traceback.format_exc())
        return False

def _set_linux_auto_start(enabled):
    """Linux 通过写入 .desktop 文件到 ~/.config/autostart 实现自启"""
    try:
        autostart_dir = os.path.expanduser("~/.config/autostart")
        desktop_file_path = os.path.join(autostart_dir, f"{APP_NAME}.desktop")

        if enabled:
            os.makedirs(autostart_dir, exist_ok=True)
            exec_cmd = _autostart_command()
            desktop_content = f"""[Desktop Entry]
Type=Application
Name={APP_NAME}
Exec={exec_cmd}
X-GNOME-Autostart-enabled=true
"""
            with open(desktop_file_path, "w", encoding="utf-8") as f:
                f.write(desktop_content)
        else:
            if os.path.exists(desktop_file_path):
                os.remove(desktop_file_path)
        return True
    except Exception:
        _log_error(traceback.format_exc())
        return False


def is_night():
    hour = datetime.now().hour
    return hour >= 23 or hour < 7


def trigger_screenshot():
    """快速调用 Windows 截图工具（Win+Shift+S 行为），失败后按序回退。"""
    try:
        os.startfile(cst.SCREENCLIP_URI)
        return True
    except Exception:
        pass
    try:
        subprocess.Popen([cst.SNIPPING_TOOL_PATH, "/clip"], shell=False)
        return True
    except Exception:
        pass
    try:
        # 兜底：用 pynput 模拟 Win+Shift+S
        from pynput.keyboard import Controller, Key

        controller = Controller()
        with controller.pressed(Key.cmd, Key.shift):
            controller.press("s")
            controller.release("s")
        return True
    except Exception:
        _log_error(traceback.format_exc())
        return False


def open_netease_playlist():
    """使用浏览器打开 kaname 歌单网页版。"""
    try:
        webbrowser.open(cst.NETEASE_PLAYLIST_URL)
        return True
    except Exception:
        _log_error(traceback.format_exc())
        return False


def desktop_path():
    """获取用户桌面路径：优先读注册表（兼容 OneDrive 重定向），失败回退 ~/Desktop。"""
    if winreg is not None:
        try:
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders",
            )
            try:
                return winreg.QueryValueEx(key, "Desktop")[0]
            finally:
                winreg.CloseKey(key)
        except Exception:
            pass
    return os.path.join(os.path.expanduser("~"), "Desktop")
