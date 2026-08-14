# -*- coding: utf-8 -*-
"""B站新动态 / 直播检测与提醒对话框。"""

import hashlib
import json
import re
import threading
import time
import traceback
import urllib.parse
from datetime import datetime, timedelta, timezone

from PySide6.QtCore import QObject, Qt, Signal, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QVBoxLayout

from qfluentwidgets import BodyLabel, PushButton, SubtitleLabel

from .constants import (
    BILIBILI_DYNAMIC_URL,
    BILIBILI_LIVE_URL,
    BILIBILI_MID,
    DYNAMIC_FILE,
)
from .ui_common import _apply_material
from .utils import _log_error, _log_info

try:
    import requests
except ImportError:  # 兜底：缺少依赖时禁用B站动态/直播提醒
    requests = None

try:
    from selenium.webdriver.edge.webdriver import WebDriver as EdgeWebDriver
    from selenium.webdriver.edge.service import Service as EdgeService
    from selenium.webdriver.edge.options import Options as EdgeOptions
    from selenium.webdriver.support.ui import WebDriverWait
    from webdriver_manager.microsoft import EdgeChromiumDriverManager
except ImportError:
    EdgeWebDriver = None
    EdgeService = None
    EdgeOptions = None
    WebDriverWait = None
    EdgeChromiumDriverManager = None

try:
    from selenium.webdriver.chrome.webdriver import WebDriver as ChromeWebDriver
    from selenium.webdriver.chrome.service import Service as ChromeService
    from selenium.webdriver.chrome.options import Options as ChromeOptions
    from webdriver_manager.chrome import ChromeDriverManager
except ImportError:
    ChromeWebDriver = None
    ChromeService = None
    ChromeOptions = None
    ChromeDriverManager = None

# ---------------------------------------------------------------------------
# B站动态 / 直播提醒
# ---------------------------------------------------------------------------
class BilibiliAPIClient:
    """B站动态/直播查询客户端，按指定路线执行，不再互为兜底。

    route="edge"：使用 Edge 无头浏览器渲染空间动态页并提取最新动态。
    route="chrome"：使用 Chrome 无头浏览器渲染空间动态页并提取最新动态。
    route="requests"：使用 requests/WBI 接口获取具体动态 ID。
    """

    _USER_AGENT = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
    _MIXIN_KEY_ENC_TAB = [
        46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
        27, 43, 5, 49, 33, 9, 56, 21, 48, 29, 57, 34, 17, 40, 25, 6,
        41, 16, 36, 28, 50, 13, 61, 12, 4, 1, 60, 38, 41, 21, 6, 10,
        3, 5, 62, 61, 34, 45, 12, 53, 12, 4, 3, 6, 8, 15, 42, 47,
    ]

    def __init__(self, route="edge"):
        self.route = route
        self._session = None
        self._img_key = None
        self._sub_key = None
        if route == "requests":
            self.ready = (requests is not None)
            if self.ready:
                _log_info("B站API客户端：使用 requests/WBI 方案")
                self._init_session()
            else:
                _log_error("B站API客户端：requests 依赖不可用，requests/WBI 方案无法启动")
        elif route == "chrome":
            self.ready = (
                ChromeWebDriver is not None
                and WebDriverWait is not None
                and ChromeDriverManager is not None
            )
            if self.ready:
                _log_info("B站API客户端：使用 Chrome 无头浏览器方案")
            else:
                _log_error("B站API客户端：Chrome/Selenium 依赖不可用")
        else:
            self.ready = (
                EdgeWebDriver is not None
                and WebDriverWait is not None
                and EdgeChromiumDriverManager is not None
            )
            if self.ready:
                _log_info("B站API客户端：使用 Edge 无头浏览器方案")
            else:
                _log_error("B站API客户端：Edge/Selenium 依赖不可用，无头浏览器方案无法启动")

    def _init_session(self):
        self._session = requests.Session()
        self._session.headers.update({
            "User-Agent": self._USER_AGENT,
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Origin": "https://space.bilibili.com",
        })
        try:
            self._session.get("https://www.bilibili.com", timeout=10)
            spi_resp = self._session.get(
                "https://api.bilibili.com/x/frontend/finger/spi",
                headers={"Referer": "https://www.bilibili.com"},
                timeout=10,
            )
            spi_data = spi_resp.json().get("data", {})
            if spi_data.get("b_3"):
                self._session.cookies.set("buvid3", spi_data["b_3"])
            if spi_data.get("b_4"):
                self._session.cookies.set("buvid4", spi_data["b_4"])
            self._refresh_wbi_keys()
            _log_info("B站API客户端：requests/WBI 方案初始化完成")
        except Exception:
            _log_error(traceback.format_exc())
            _log_error("B站API客户端：requests/WBI 方案初始化失败")

    def _refresh_wbi_keys(self):
        resp = self._session.get(
            "https://api.bilibili.com/x/web-interface/nav",
            headers={"Referer": "https://www.bilibili.com"},
            timeout=10,
        )
        data = resp.json()["data"]
        img_url = data["wbi_img"]["img_url"]
        sub_url = data["wbi_img"]["sub_url"]
        self._img_key = re.search(r"/([^/]+)\.png", img_url).group(1)
        self._sub_key = re.search(r"/([^/]+)\.png", sub_url).group(1)

    def _mixin_key(self, raw):
        salt = ""
        for i in range(32):
            salt += raw[i % self._MIXIN_KEY_ENC_TAB[i]]
        return salt[:32]

    def _sign_wbi(self, params):
        params["wts"] = int(time.time())
        sorted_params = dict(sorted(params.items()))
        query = urllib.parse.urlencode(sorted_params)
        salt = self._mixin_key(self._img_key + self._sub_key)
        params["w_rid"] = hashlib.md5((query + salt).encode()).hexdigest()
        return params

    def _fetch_dynamic_items_from_browser(self):
        """使用 Edge 无头浏览器渲染空间动态页，从 DOM 中提取最近动态条目列表。

        每个条目为字典 {text, time, link, live}：
        - text：动态文字内容（拼接多个可能存在的文本节点）
        - time：相对时间文本
        - link：详情页链接（opus / video 等），文字动态可能为空
        - live：是否为直播卡片
        """
        if EdgeWebDriver is None or EdgeOptions is None or EdgeService is None or WebDriverWait is None or EdgeChromiumDriverManager is None:
            return None
        driver = None
        try:
            options = EdgeOptions()
            options.add_argument("--headless=new")
            options.add_argument("--disable-gpu")
            options.add_argument("--window-size=1280,720")
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            options.add_argument("--disable-blink-features=AutomationControlled")
            options.add_argument("--user-agent=" + self._USER_AGENT)
            service = EdgeService(EdgeChromiumDriverManager().install())
            driver = EdgeWebDriver(service=service, options=options)
            driver.set_page_load_timeout(30)
            extract_js = """
                var items = document.querySelectorAll('.bili-dyn-list__item');
                var out = [];
                for (var i = 0; i < items.length; i++) {
                    var el = items[i];
                    var nodes = el.querySelectorAll(
                        '.dyn-card-opus__summary, .bili-dyn-content__orig__desc, '
                        + '.bili-dyn-content__forw__desc, .bili-rich-text__content'
                    );
                    var text = '';
                    for (var j = 0; j < nodes.length; j++) {
                        var t = nodes[j].textContent.trim();
                        if (t) text += ' ' + t;
                    }
                    text = text.trim();
                    var timeNode = el.querySelector('.bili-dyn-time');
                    var time = timeNode ? timeNode.textContent.trim() : '';
                    var linkNode = el.querySelector('.bili-dyn-time a')
                        || el.querySelector('a[href*="/opus/"]')
                        || el.querySelector('a[href*="/video/"]');
                    var link = linkNode ? linkNode.href : '';
                    var liveSelectors = '.live-card, .bili-live-card, .bili-dyn-live, '
                        + '.bili-dyn-card-live, [data-module="live"]';
                    var live = !!el.querySelector(liveSelectors)
                        || (link && link.indexOf('live.bilibili.com') !== -1)
                        || text.indexOf('直播中') !== -1;
                    out.push({text: text, time: time, link: link, live: live});
                }
                return out;
            """
            items = None
            for attempt in range(2):
                if attempt:
                    _log_info("无头浏览器 DOM 为空，刷新页面后重试")
                    driver.refresh()
                else:
                    driver.get(BILIBILI_DYNAMIC_URL)
                try:
                    WebDriverWait(driver, 15).until(
                        lambda d: d.execute_script(
                            "return document.querySelectorAll('.bili-dyn-list__item').length > 0"
                        )
                    )
                except Exception:
                    title = driver.title
                    _log_info(
                        "无头浏览器等待动态列表超时: title={}, url={}".format(
                            title, driver.current_url
                        )
                    )
                items = driver.execute_script(extract_js)
                if items:
                    break
            _log_info("无头浏览器 DOM 提取到 {} 条动态".format(len(items) if items else 0))
            return items
        except Exception:
            _log_error(traceback.format_exc())
            _log_error("无头浏览器 DOM 提取动态失败")
            return None
        finally:
            if driver is not None:
                try:
                    driver.quit()
                except Exception:
                    pass

    def _fetch_dynamic_items_from_chrome(self):
        """使用 Chrome 无头浏览器渲染空间动态页，从 DOM 中提取最近动态条目列表。

        每个条目为字典 {text, time, link, live}：
        - text：动态文字内容（拼接多个可能存在的文本节点）
        - time：相对时间文本
        - link：详情页链接（opus / video 等），文字动态可能为空
        - live：是否为直播卡片
        """
        if ChromeWebDriver is None or ChromeService is None or ChromeOptions is None or ChromeDriverManager is None:
            return None
        driver = None
        try:
            options = ChromeOptions()
            options.add_argument("--headless=new")
            options.add_argument("--disable-gpu")
            options.add_argument("--window-size=1280,720")
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            options.add_argument("--disable-blink-features=AutomationControlled")
            options.add_argument("--user-agent=" + self._USER_AGENT)
            service = ChromeService(ChromeDriverManager().install())
            driver = ChromeWebDriver(service=service, options=options)
            driver.set_page_load_timeout(30)
            extract_js = """
                var items = document.querySelectorAll('.bili-dyn-list__item');
                var out = [];
                for (var i = 0; i < items.length; i++) {
                    var el = items[i];
                    var nodes = el.querySelectorAll(
                        '.dyn-card-opus__summary, .bili-dyn-content__orig__desc, '
                        + '.bili-dyn-content__forw__desc, .bili-rich-text__content'
                    );
                    var text = '';
                    for (var j = 0; j < nodes.length; j++) {
                        var t = nodes[j].textContent.trim();
                        if (t) text += ' ' + t;
                    }
                    text = text.trim();
                    var timeNode = el.querySelector('.bili-dyn-time');
                    var time = timeNode ? timeNode.textContent.trim() : '';
                    var linkNode = el.querySelector('.bili-dyn-time a')
                        || el.querySelector('a[href*="/opus/"]')
                        || el.querySelector('a[href*="/video/"]');
                    var link = linkNode ? linkNode.href : '';
                    var liveSelectors = '.live-card, .bili-live-card, .bili-dyn-live, '
                        + '.bili-dyn-card-live, [data-module="live"]';
                    var live = !!el.querySelector(liveSelectors)
                        || (link && link.indexOf('live.bilibili.com') !== -1)
                        || text.indexOf('直播中') !== -1;
                    out.push({text: text, time: time, link: link, live: live});
                }
                return out;
            """
            items = None
            for attempt in range(2):
                if attempt:
                    _log_info("无头浏览器 DOM 为空，刷新页面后重试")
                    driver.refresh()
                else:
                    driver.get(BILIBILI_DYNAMIC_URL)
                try:
                    WebDriverWait(driver, 15).until(
                        lambda d: d.execute_script(
                            "return document.querySelectorAll('.bili-dyn-list__item').length > 0"
                        )
                    )
                except Exception:
                    title = driver.title
                    _log_info(
                        "无头浏览器等待动态列表超时: title={}, url={}".format(
                            title, driver.current_url
                        )
                    )
                items = driver.execute_script(extract_js)
                if items:
                    break
            _log_info("无头浏览器 DOM 提取到 {} 条动态".format(len(items) if items else 0))
            return items
        except Exception:
            _log_error(traceback.format_exc())
            _log_error("无头浏览器 DOM 提取动态失败")
            return None
        finally:
            if driver is not None:
                try:
                    driver.quit()
                except Exception:
                    pass

    @staticmethod
    def _is_pinned(item):
        tag = (item.get("modules") or {}).get("module_tag")
        if tag and tag.get("text") == "置顶":
            return True
        return False

    @staticmethod
    def _is_live_card(item):
        """判断该条目是否为直播卡片，不应被视为新动态。"""
        dtype = item.get("type") or ""
        if isinstance(dtype, str) and dtype.startswith("DYNAMIC_TYPE_LIVE"):
            return True
        live = (item.get("modules") or {}).get("module_dynamic", {}).get("live", {})
        if live and live.get("live_state") == 1:
            return True
        return False

    @staticmethod
    def _extract_dynamic_text(item):
        md = item.get("modules", {}).get("module_dynamic", {}) or {}
        text = (md.get("desc") or {}).get("text", "")
        if text:
            return text.strip()
        major = md.get("major") or {}
        archive = major.get("archive")
        if archive:
            title = archive.get("title", "")
            if title:
                return title.strip()
        opus = major.get("opus")
        if opus:
            summary = (opus.get("summary") or {}).get("text", "")
            if summary:
                return summary.strip()
            title = opus.get("title", "")
            if title:
                return title.strip()
        return ""

    def _pick_latest_real_dynamic(self, items):
        """跳过置顶与直播卡片，返回最新真实动态条目。"""
        skipped_pinned = 0
        skipped_live = 0
        for it in items:
            if self._is_pinned(it):
                skipped_pinned += 1
                continue
            if self._is_live_card(it):
                skipped_live += 1
                continue
            return it, skipped_pinned, skipped_live
        return None, skipped_pinned, skipped_live

    def _extract_live_on_from_items(self, items):
        """从动态列表里是否存在直播卡片推断直播状态。

        B 站动态列表中的直播卡片即代表当前正在直播，因此直接复用
        _is_live_card 的判断：存在任意直播卡片即认为在播。
        """
        return any(self._is_live_card(it) for it in items or [])

    def _do_fetch(self):
        """发起一次带 WBI 签名的动态接口请求，返回原始 JSON。"""
        params = {
            "host_mid": BILIBILI_MID,
            "offset": "",
            "timezone_offset": "-480",
            "platform": "web",
            "web_location": "333.1387",
            "features": (
                "itemOpusStyle,listOnlyfans,opusBigCover,onlyfansVote,"
                "forwardListHidden,decorationCard,commentsNewVersion,"
                "onlyfansAssetsV2,ugcDelete,onlyfansQaCard"
            ),
            # 注入哑值 dm_img 风控参数，尝试降低 -352/412 概率
            "dm_img_list": "[]",
            "dm_img_str": "",
            "dm_cover_img_str": "",
            "dm_img_inter": "",
        }
        self._sign_wbi(params)
        resp = self._session.get(
            "https://api.bilibili.com/x/polymer/web-dynamic/v1/feed/space",
            params=params,
            headers={"Referer": BILIBILI_DYNAMIC_URL},
            timeout=15,
        )
        return resp.json()

    def fetch_latest_dynamic(self):
        """获取 kaname 最新一条B站动态，并检测是否正在直播。

        返回值：(dynamic_id, text, link, is_live) 或 None（失败时）。
        严格按初始化时指定的路线执行，不再互为兜底。
        """
        if self.route == "requests":
            return self._fetch_latest_dynamic_requests()
        elif self.route == "chrome":
            return self._fetch_latest_dynamic_chrome()
        return self._fetch_latest_dynamic_browser()

    def _fetch_latest_dynamic_browser(self):
        """Edge 无头浏览器方案：从渲染后的 DOM 提取最新动态。

        B 站新版空间页已移除 __INITIAL_STATE__，改为服务端渲染卡片列表。
        这里用 JS 读取 DOM，拿到文字、时间、链接，并以内容哈希作为 dynamic_id
        用于判断是否有新动态。置顶动态通过内容包含“互动守则”识别并跳过。
        """
        items = self._fetch_dynamic_items_from_browser()
        if not items:
            return None
        try:
            live_on = any(item.get("live") for item in items)
            skipped_pinned = 0
            skipped_live = 0
            latest = None
            for item in items:
                text = (item.get("text") or "").strip()
                if "互动守则" in text:
                    skipped_pinned += 1
                    continue
                if item.get("live"):
                    skipped_live += 1
                    continue
                latest = item
                break
            if latest is None:
                _log_info(
                    "动态列表中全是置顶/直播卡片，未找到最新发布动态"
                    "（live_on={}）".format(live_on)
                )
                # 如果检测到直播，返回 None 作为 dynamic_id，避免把直播卡片误判为新动态；
                # 直播状态仍由 live_on 传递回监控线程处理
                if live_on:
                    return None, "", BILIBILI_LIVE_URL, True
                return None
            text = latest.get("text", "").strip()
            text = " ".join(text.split())
            link = latest.get("link") or BILIBILI_DYNAMIC_URL
            did = hashlib.md5((text + link).encode("utf-8")).hexdigest()[:16]
            _log_info(
                "无头浏览器动态检查成功: dynamic_id={}, 跳过置顶{}, 跳过直播卡片{}, text={}".format(
                    did, skipped_pinned, skipped_live, text[:40]
                )
            )
            return did, text, link, live_on
        except Exception:
            _log_error(traceback.format_exc())
            return None

    def _fetch_latest_dynamic_chrome(self):
        """Chrome 无头浏览器方案：从渲染后的 DOM 提取最新动态。

        B 站新版空间页已移除 __INITIAL_STATE__，改为服务端渲染卡片列表。
        这里用 JS 读取 DOM，拿到文字、时间、链接，并以内容哈希作为 dynamic_id
        用于判断是否有新动态。置顶动态通过内容包含“互动守则”识别并跳过。
        """
        items = self._fetch_dynamic_items_from_chrome()
        if not items:
            return None
        try:
            live_on = any(item.get("live") for item in items)
            skipped_pinned = 0
            skipped_live = 0
            latest = None
            for item in items:
                text = (item.get("text") or "").strip()
                if "互动守则" in text:
                    skipped_pinned += 1
                    continue
                if item.get("live"):
                    skipped_live += 1
                    continue
                latest = item
                break
            if latest is None:
                _log_info(
                    "动态列表中全是置顶/直播卡片，未找到最新发布动态"
                    "（live_on={}）".format(live_on)
                )
                # 如果检测到直播，返回 None 作为 dynamic_id，避免把直播卡片误判为新动态；
                # 直播状态仍由 live_on 传递回监控线程处理
                if live_on:
                    return None, "", BILIBILI_LIVE_URL, True
                return None
            text = latest.get("text", "").strip()
            text = " ".join(text.split())
            link = latest.get("link") or BILIBILI_DYNAMIC_URL
            did = hashlib.md5((text + link).encode("utf-8")).hexdigest()[:16]
            _log_info(
                "无头浏览器动态检查成功: dynamic_id={}, 跳过置顶{}, 跳过直播卡片{}, text={}".format(
                    did, skipped_pinned, skipped_live, text[:40]
                )
            )
            return did, text, link, live_on
        except Exception:
            _log_error(traceback.format_exc())
            return None

    def _fetch_latest_dynamic_requests(self):
        """requests/WBI 方案：获取具体动态 ID。"""
        if not self._session:
            return None
        try:
            data = self._do_fetch()
            code = data.get("code")
            if code == -352:
                _log_error("B站动态接口触发风控(-352)，尝试刷新 WBI 后重试")
                self._refresh_wbi_keys()
                data = self._do_fetch()
                code = data.get("code")
            if code != 0:
                _log_error(
                    "B站动态接口返回非0状态码: code={}, message={}".format(
                        code, data.get("message")
                    )
                )
                return None
            items = data.get("data", {}).get("items", [])
            if not items:
                return None
            live_on = self._extract_live_on_from_items(items)
            item, skipped_pinned, skipped_live = self._pick_latest_real_dynamic(items)
            if item is None:
                _log_info(
                    "动态列表中全是置顶/直播卡片，未找到最新发布动态"
                    "（live_on={}）".format(live_on)
                )
                if live_on:
                    return None, "", BILIBILI_LIVE_URL, True
                return None
            did = item.get("id_str")
            if not did:
                return None
            text = self._extract_dynamic_text(item)
            link = "https://t.bilibili.com/{}".format(did)
            _log_info(
                "requests 动态检查成功: dynamic_id={}, 跳过置顶{}, 跳过直播卡片{}, text={}".format(
                    did, skipped_pinned, skipped_live, text[:40]
                )
            )
            return did, text, link, live_on
        except Exception:
            _log_error(traceback.format_exc())
            return None


class AlertDialog(QDialog):
    """新动态 / 开播提醒对话框：Fluent 风格，不自动关闭，去看看按钮底部居中。"""

    def __init__(self, title, body, link, parent=None):
        super().__init__(parent)
        self.link = link
        self.setWindowTitle(title)
        self.setWindowFlags(Qt.Dialog | Qt.WindowCloseButtonHint)
        # 缩小弹窗：窄宽度 + 紧凑边距，按钮保持底部居中
        self.setMinimumWidth(340)
        self.setMaximumWidth(460)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)
        self.title_label = SubtitleLabel(title, self)
        layout.addWidget(self.title_label)
        self.body_label = BodyLabel(body, self)
        self.body_label.setTextFormat(Qt.PlainText)
        self.body_label.setWordWrap(True)
        layout.addWidget(self.body_label)
        btn = PushButton("去看看", self)
        btn.setMinimumWidth(120)
        btn.clicked.connect(self._open_link)
        layout.addWidget(btn, alignment=Qt.AlignCenter)
        self.setStyleSheet("QDialog { background-color: #FAFAFA; }")
        _apply_material(self)

    def _open_link(self):
        QDesktopServices.openUrl(QUrl(self.link))
        self.accept()


class BilibiliMonitor(QObject):
    """后台线程：按中国大陆时间高峰/非高峰间隔轮询动态，同时检测直播状态。"""

    new_dynamic = Signal(str, str)  # text, link
    live_started = Signal()
    want_play = Signal()  # 非高峰自动轮询且没有新动态/开播时发射，用于播放 want

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pet = parent
        self._stop = threading.Event()
        self._flag_livestream = False
        self._last_dynamic_id = self._load_last_dynamic()
        self._poll_counter = 0
        self._client = None
        self._check_lock = threading.Lock()

    def _ensure_client(self):
        if self._client is None:
            route = self.pet.settings.get("bilibili_route", "edge")
            self._client = BilibiliAPIClient(route=route)

    def reset_client(self):
        """设置路线切换后调用，强制下次检查时按新路线重建客户端。"""
        with self._check_lock:
            self._client = None

    def _load_last_dynamic(self):
        try:
            with open(DYNAMIC_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data.get("last_id")
        except Exception:
            return None

    def _save_last_dynamic(self, did):
        try:
            with open(DYNAMIC_FILE, "w", encoding="utf-8") as f:
                json.dump({"last_id": did}, f, ensure_ascii=False)
        except Exception:
            pass

    def _is_peak(self):
        """判断当前是否处于高峰时段（16-17 点、19:30-21:30，中国大陆时间）。"""
        china_now = datetime.now(timezone(timedelta(hours=8)))
        hour = china_now.hour + china_now.minute / 60.0
        return (16 <= hour < 17) or (19.5 <= hour < 21.5)

    def _poll_interval(self):
        """高峰 16-17 点、19:30-21:30 每 2 分钟轮询，其余使用设置中的非高峰间隔。"""
        if self._is_peak():
            return 120
        interval_min = 10
        if self.pet is not None:
            interval_min = self.pet.settings.get("bilibili_poll_interval_min", 10)
        return max(1, interval_min) * 60

    def check_dynamic(self, manual=False):
        """查询最新动态，若有变化则发射新动态信号；同时检测直播状态。

        参数：
            manual: 是否为鼠标中键手动触发。手动触发不额外发射 want_play。
        """
        # 只在获取客户端和读取设置时加锁，耗时的 fetch 放到锁外执行，
        # 避免设置里切换路线时主线程被长时间阻塞。
        with self._check_lock:
            _log_info("开始检查B站动态/直播状态")
            self._ensure_client()
            client = self._client

        result = client.fetch_latest_dynamic() if client else None

        with self._check_lock:
            # 如果查询期间用户切换了路线，客户端已被重置，丢弃本次结果
            if client is not self._client:
                _log_info("查询期间路线已切换，丢弃本次结果")
                return

        if result is None:
            _log_info("B站动态检查未获取到结果")
            if not manual and not self._is_peak():
                self.want_play.emit()
            return

        did, text, link, live_on = result
        has_news = False
        if did is not None:
            if self._last_dynamic_id is None:
                self._last_dynamic_id = did
                self._save_last_dynamic(did)
                _log_info("首次运行，记录当前最新动态ID: {}".format(did))
            elif did != self._last_dynamic_id:
                self._last_dynamic_id = did
                self._save_last_dynamic(did)
                _log_info("检测到新动态，发射提醒信号: {}".format(did))
                has_news = True
                self.new_dynamic.emit(text, link)
        if live_on:
            if not self._flag_livestream:
                self._flag_livestream = True
                _log_info("检测到要开播，发射开播提醒信号")
                has_news = True
                self.live_started.emit()
        else:
            self._flag_livestream = False

        # 自动查询 want 规则：低频每次必播；高频只有检测到新动态/开播才播。
        # 手动查询由 _play_want 直接播放，不通过本信号。
        if not manual and (not self._is_peak() or has_news):
            self.want_play.emit()

    def run(self):
        """后台循环：启动时立即检查一次，之后按轮询间隔检查。"""
        if self.pet is not None and not self.pet.settings.get("bilibili_reminder", True):
            _log_info("B站新动态/开播提醒已关闭，后台轮询不启动")
            return
        self._poll_counter = 0
        self.check_dynamic(manual=False)
        while not self._stop.is_set():
            interval = self._poll_interval()
            if self._poll_counter >= interval:
                self.check_dynamic(manual=False)
                self._poll_counter = 0
            time.sleep(1)
            self._poll_counter += 1

    def stop(self):
        self._stop.set()

    def manual_check_dynamic(self):
        """鼠标中键等手动触发：在后台线程立即检查一次动态。"""
        threading.Thread(target=self.check_dynamic, args=(True,), daemon=True).start()


