# -*- coding: utf-8 -*-
"""雲磁带：歌切播放器与 B 站音频获取。"""

import os
import sys
import random
import re
import threading
import time
import traceback

from PySide6.QtCore import QObject, QEvent, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from qfluentwidgets import (
    BodyLabel,
    CaptionLabel,
    FluentIcon,
    SimpleCardWidget,
    Slider,
    TransparentToolButton,
)

from .ui_common import _apply_material
from .utils import _log_error, _next_track_icon

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
except ImportError:
    QAudioOutput = None
    QMediaPlayer = None

try:
    import requests
except ImportError:
    requests = None

# ---------------------------------------------------------------------------
# 雲磁带：歌切播放器
# ---------------------------------------------------------------------------
if sys.platform.startswith("win"):
    CLOUD_TAPE_DIR = os.path.join(
        os.environ.get("APPDATA") or os.path.expanduser("~"), "KanamePet", "CloudTape"
    )
else:
    CLOUD_TAPE_DIR = os.path.join(
        os.path.expanduser("~"), ".kanamepet", "CloudTape"
    )

class BiliAudioFetcher(QObject):
    """从 B 站收藏夹随机抽取视频，并缓存其音频与封面到本地。"""

    error = Signal(str)
    ready = Signal(str, str, str, str)  # 本地音频路径, 视频标题, UP主名字, 本地封面路径

    def __init__(self, cache_dir, cache_limit, parent=None):
        super().__init__(parent)
        self.cache_dir = cache_dir
        self.cache_limit = cache_limit
        self.fav_url = ""
        self._exclude_bvid = None
        self._up_name_cache = {}
        os.makedirs(self.cache_dir, exist_ok=True)
        # 复用连接并统一请求头，降低被 B 站/CDN 直接断连的概率
        self._session = requests.Session() if requests else None
        if self._session is not None:
            self._session.headers.update({
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Accept": "*/*",
                "Accept-Language": "zh-CN,zh;q=0.9",
                "Accept-Encoding": "gzip, deflate, br",
            })

    def set_fav_url(self, url):
        self.fav_url = url.strip()

    def set_cache_limit(self, limit):
        self.cache_limit = max(1, int(limit))

    def _request_with_retry(self, method, url, **kwargs):
        """带重试的 HTTP 请求：遇到连接被重置/超时等瞬断时自动重试。"""
        if self._session is None:
            raise RuntimeError("requests 不可用")
        retries = kwargs.pop("_retries", 3)
        last_exc = None
        for attempt in range(retries):
            try:
                return self._session.request(method, url, **kwargs)
            except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
                last_exc = e
                # 指数退避：0.5s、1s、2s
                time.sleep(0.5 * (2 ** attempt))
        raise last_exc

    @staticmethod
    def _friendly_error(exc):
        """把底层网络异常翻译成用户看得懂的中文提示。"""
        msg = str(exc)
        low = msg.lower()
        if "remote end closed connection" in low or "connection aborted" in low:
            return "B 站连接被中断了，要帮你换一首试试～"
        if "timeout" in low:
            return "B 站响应有点慢，请稍稍等一下哦～"
        if "no such host" in low or "getaddrinfo" in low:
            return "诶，网络好像断了？人，检查下网络吧～"
        return "B站响应有点奇怪，请等一下再听歌吧～"

    def fetch_and_play(self, exclude_bvid=None):
        """在后台线程启动随机抽取与下载流程。"""
        self._exclude_bvid = exclude_bvid
        threading.Thread(target=self._work, daemon=True).start()

    def _work(self):
        """抽取并下载音频；遇到网络瞬断时自动换一首重试，避免把原始异常抛给用户。"""
        max_attempts = 3
        last_error = None
        for attempt in range(max_attempts):
            try:
                bvid, title, up_name, cover_url = self._pick_random_video()
                if not bvid:
                    self.error.emit("无法从收藏夹获取视频，请检查收藏夹链接。")
                    return
                local_path = os.path.join(self.cache_dir, bvid + ".m4a")
                cover_path = os.path.join(self.cache_dir, bvid + ".jpg")
                if os.path.exists(local_path):
                    self._ensure_cover(cover_url, cover_path)
                    self.ready.emit(local_path, title or bvid, up_name,
                                    cover_path if os.path.exists(cover_path) else "")
                    self._trim_cache()
                    return
                audio_url = self._get_audio_url(bvid)
                if not audio_url:
                    # 单个视频拿不到音频地址，尝试换一首（特别是风控只针对某些视频时）
                    last_error = RuntimeError("无法获取该视频的音频地址。")
                    continue
                self._download(audio_url, local_path)
                self._ensure_cover(cover_url, cover_path)
                self._trim_cache()
                self.ready.emit(local_path, title or bvid, up_name,
                                cover_path if os.path.exists(cover_path) else "")
                return
            except requests.exceptions.RequestException as e:
                # 网络瞬断：记录日志，进入下一次换一首重试
                _log_error(traceback.format_exc())
                last_error = e
                continue
            except Exception as e:
                # 其他未知异常：记录日志后直接给出友好提示
                _log_error(traceback.format_exc())
                self.error.emit(self._friendly_error(e))
                return
        # 所有尝试都失败后才显示最终友好提示
        if last_error is not None:
            self.error.emit(self._friendly_error(last_error))
        else:
            self.error.emit("连续几首都拿不到音频，先休息一下吧～")

    def _pick_random_video(self):
        """返回 (bvid, title, up_name, cover_url)；标题为空时回退到 bvid。

        同时支持标准收藏夹 URL 与投稿合集/系列 URL（如 .../lists/{id}?type=season）。
        当源中不止一个视频时，会尽量避免随机到当前正在播放的同一首歌。
        """
        if not self.fav_url or requests is None:
            return None, None, None, None

        try:
            # 投稿合集 / 新版列表: /lists/{id}?type=season 等
            season_match = re.search(r"/lists/(\d+)", self.fav_url)
            fid_match = re.search(r"[?&]fid=(\d+)", self.fav_url)
            if season_match:
                season_id = season_match.group(1)
                mid_match = re.search(r"space\.bilibili\.com/(\d+)", self.fav_url)
                mid = mid_match.group(1) if mid_match else ""
                picker = lambda: self._pick_from_season(mid, season_id)
            elif fid_match:
                media_id = fid_match.group(1)
                picker = lambda: self._pick_from_fav(media_id)
            else:
                return None, None, None, None
        except Exception:
            return None, None, None, None

        # 多次尝试，避免换歌时随机到同一首（源内只有一个视频时无法避免）
        last = None
        for _ in range(3):
            bvid, title, up_name, cover_url, total = picker()
            last = (bvid, title, up_name, cover_url)
            if not bvid:
                return last
            if self._exclude_bvid and total > 1 and bvid == self._exclude_bvid:
                continue
            return last
        return last

    def _pick_from_fav(self, media_id):
        """从标准收藏夹随机抽取，返回 (bvid, title, up_name, cover_url, total)。"""
        list_url = "https://api.bilibili.com/x/v3/fav/resource/list"
        headers = {"Referer": "https://www.bilibili.com/"}
        page_size = 20
        resp = self._request_with_retry(
            "GET",
            list_url,
            params={"media_id": media_id, "pn": 1, "ps": page_size, "platform": "web"},
            headers=headers,
            timeout=15,
        )
        data = resp.json().get("data", {}) or {}
        total = data.get("info", {}).get("media_count", 0)
        medias = data.get("medias", []) or []
        if not total or not medias:
            return None, None, None, None, 0
        total_pages = max(1, (total + page_size - 1) // page_size)
        target_page = random.randint(1, total_pages)
        if target_page != 1:
            resp = self._request_with_retry(
                "GET",
                list_url,
                params={
                    "media_id": media_id,
                    "pn": target_page,
                    "ps": page_size,
                    "platform": "web",
                },
                headers=headers,
                timeout=15,
            )
            medias = (resp.json().get("data", {}) or {}).get("medias", []) or []
        if not medias:
            return None, None, None, None, total
        picked = random.choice(medias)
        up_name = picked.get("upper", {}).get("name", "")
        return (picked.get("bvid"), picked.get("title", ""), up_name,
                picked.get("cover", ""), total)

    def _pick_from_season(self, mid, season_id):
        """从投稿合集（season）随机抽取，返回 (bvid, title, up_name, cover_url, total)。"""
        url = "https://api.bilibili.com/x/polymer/web-space/seasons_archives_list"
        headers = {"Referer": "https://space.bilibili.com/"}
        page_size = 30
        resp = self._request_with_retry(
            "GET",
            url,
            params={"mid": mid, "season_id": season_id, "page_num": 1, "page_size": page_size},
            headers=headers,
            timeout=15,
        )
        data = resp.json().get("data", {}) or {}
        meta = data.get("meta", {}) or {}
        total = meta.get("total", 0) or data.get("page", {}).get("total", 0)
        archives = data.get("archives", []) or []
        if not total or not archives:
            return None, None, None, None, 0
        total_pages = max(1, (total + page_size - 1) // page_size)
        target_page = random.randint(1, total_pages)
        if target_page != 1:
            resp = self._request_with_retry(
                "GET",
                url,
                params={
                    "mid": mid,
                    "season_id": season_id,
                    "page_num": target_page,
                    "page_size": page_size,
                },
                headers=headers,
                timeout=15,
            )
            data = resp.json().get("data", {}) or {}
            archives = data.get("archives", []) or []
        if not archives:
            return None, None, None, None, total
        picked = random.choice(archives)
        up_name = self._fetch_up_name(mid)
        return (picked.get("bvid"), picked.get("title", ""), up_name,
                picked.get("pic", ""), total)

    def _fetch_up_name(self, mid):
        """根据 mid 获取 UP 主昵称，结果做简单缓存。"""
        if not mid or mid in self._up_name_cache:
            return self._up_name_cache.get(mid, "")
        if requests is None:
            return ""
        try:
            url = "https://api.bilibili.com/x/web-interface/card"
            headers = {"Referer": "https://space.bilibili.com/"}
            resp = self._request_with_retry(
                "GET", url, params={"mid": mid}, headers=headers, timeout=10
            )
            data = resp.json()
            if data.get("code") == 0:
                name = data.get("data", {}).get("card", {}).get("name", "")
                self._up_name_cache[mid] = name
                return name
        except Exception:
            _log_error(traceback.format_exc())
        return ""

    def _get_audio_url(self, bvid):
        if requests is None:
            return None
        view_url = "https://api.bilibili.com/x/web-interface/view"
        resp = self._request_with_retry(
            "GET", view_url, params={"bvid": bvid}, timeout=15
        )
        data = resp.json()
        if data.get("code") != 0 or not data.get("data"):
            return None
        cid = data["data"].get("cid")
        if not cid:
            return None
        play_url = "https://api.bilibili.com/x/player/playurl"
        params = {
            "bvid": bvid,
            "cid": cid,
            "qn": 80,
            "fnval": 80,
            "fnver": 0,
            "fourk": 1,
        }
        resp = self._request_with_retry(
            "GET", play_url, params=params, timeout=15
        )
        data = resp.json()
        if data.get("code") != 0 or not data.get("data"):
            return None
        audios = data["data"].get("dash", {}).get("audio", [])
        if not audios:
            return None
        return audios[0].get("base_url") or audios[0].get("baseUrl")

    def _ensure_cover(self, cover_url, cover_path):
        """若收藏夹接口返回了封面且本地尚未缓存，则下载封面。"""
        if not cover_url or os.path.exists(cover_path):
            return
        try:
            self._download_cover(cover_url, cover_path)
        except Exception:
            _log_error(traceback.format_exc())

    def _download(self, url, path):
        if requests is None:
            return
        headers = {"Referer": "https://www.bilibili.com/"}
        resp = self._request_with_retry(
            "GET", url, headers=headers, timeout=60, stream=True
        )
        with open(path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)

    def _download_cover(self, url, path):
        """下载投稿封面图。"""
        if requests is None:
            return
        headers = {"Referer": "https://www.bilibili.com/"}
        resp = self._request_with_retry(
            "GET", url, headers=headers, timeout=15
        )
        with open(path, "wb") as f:
            f.write(resp.content)

    def _trim_cache(self):
        """按缓存数量上限清理最旧的音频，同时删除对应的封面。"""
        audio_files = []
        for name in os.listdir(self.cache_dir):
            p = os.path.join(self.cache_dir, name)
            if os.path.isfile(p) and name.lower().endswith(".m4a"):
                audio_files.append((os.path.getmtime(p), p))
        audio_files.sort()
        while len(audio_files) > self.cache_limit:
            _, p = audio_files.pop(0)
            bvid = os.path.splitext(os.path.basename(p))[0]
            cover = os.path.join(self.cache_dir, bvid + ".jpg")
            try:
                os.remove(p)
            except Exception:
                pass
            try:
                os.remove(cover)
            except Exception:
                pass


class CloudTapePlayer(QWidget):
    """雲磁带播放器：卡片内容区 + 封面图 + 进度条与控制按钮。"""

    # 成功开始播放一首新曲目时发出（用于养成奖励）
    playback_started = Signal()

    def __init__(self, pet, parent=None):
        # 作为独立顶级窗口打开；作为 PetWindow 的子窗口创建 native window 时
        # 会触发 access violation，具体原因与重构后的模块状态有关。
        super().__init__(None)
        self.pet = pet
        self.setWindowTitle("雲磁带")
        self.setWindowFlags(Qt.Window | Qt.WindowCloseButtonHint)
        self.setFixedSize(500, 150)
        if not pet.windowIcon().isNull():
            self.setWindowIcon(pet.windowIcon())

        self._fetcher = BiliAudioFetcher(
            cache_dir=CLOUD_TAPE_DIR,
            cache_limit=pet.settings.get("cloud_tape_cache_limit", 5),
        )
        self._fetcher.set_fav_url(pet.settings.get("cloud_tape_fav_url", ""))
        self._fetcher.error.connect(self._on_fetch_error)
        self._fetcher.ready.connect(self._on_audio_ready)

        # 延迟初始化 Qt Multimedia：等用户点击播放时再创建 QMediaPlayer，
        # 避免在窗口构造期间初始化 FFmpeg 引发冲突。
        self._player = None
        self._audio_output = None

        self._bvid = ""
        self._loop_mode = False
        self._user_seeking = False
        self._style_applied = False
        self._build_ui()

    def showEvent(self, event):
        """窗口显示并创建 native window 后再应用样式与材质效果，
        避免在窗口构造期间触发 access violation。"""
        super().showEvent(event)
        if not self._style_applied:
            self._style_applied = True
            self.setStyleSheet("QWidget { background-color: #FAFAFA; }")
            try:
                _apply_material(self)
            except Exception:
                pass

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(8)

        # 内容卡片：左侧标题/信息/控制 + 右侧封面图
        card = SimpleCardWidget(self)
        card.setStyleSheet("background-color: #FFFFFF;")
        card_layout = QHBoxLayout(card)
        card_layout.setContentsMargins(12, 12, 12, 12)
        card_layout.setSpacing(12)

        left_layout = QVBoxLayout()
        left_layout.setSpacing(6)
        left_layout.setContentsMargins(0, 0, 0, 0)

        self.song_label = BodyLabel("点击播放随机抽取歌切", card)
        self.song_label.setTextFormat(Qt.PlainText)
        self.song_label.setWordWrap(True)
        self.song_label.setMinimumHeight(28)
        self.song_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        # 显式指定深色文字，避免 Windows 深色主题下 Fluent 标签使用白色文字
        # 而在白色卡片背景上不可见
        self.song_label.setStyleSheet("color: #333333; background-color: transparent;")
        left_layout.addWidget(self.song_label)

        info_layout = QHBoxLayout()
        info_layout.setSpacing(12)
        self.bvid_label = CaptionLabel("", card)
        self.bvid_label.setStyleSheet("background-color: transparent; color: #666666;")
        self.bvid_label.installEventFilter(self)
        info_layout.addWidget(self.bvid_label)
        self.up_label = CaptionLabel("", card)
        self.up_label.setStyleSheet("background-color: transparent; color: #666666;")
        info_layout.addWidget(self.up_label)
        info_layout.addStretch(1)
        left_layout.addLayout(info_layout)

        control_layout = QHBoxLayout()
        control_layout.setSpacing(8)
        self.progress = Slider(Qt.Horizontal, card)
        self.progress.setRange(0, 0)
        self.progress.setMaximumWidth(220)
        self.progress.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.progress.installEventFilter(self)
        if self.progress.handle is not None:
            self.progress.handle.installEventFilter(self)
        control_layout.addWidget(self.progress, 1)

        media_ok = QMediaPlayer is not None and QAudioOutput is not None

        self.loop_btn = TransparentToolButton(FluentIcon.SYNC, card)
        self.loop_btn.setToolTip("单曲循环：关")
        self.loop_btn.setEnabled(media_ok)
        self.loop_btn.setFixedSize(30, 30)
        self.loop_btn.setIconSize(QSize(20, 20))
        self.loop_btn.clicked.connect(self._toggle_loop)
        self._update_loop_btn_visual()
        control_layout.addWidget(self.loop_btn)

        self.play_btn = TransparentToolButton(FluentIcon.PLAY_SOLID, card)
        self.play_btn.setToolTip("播放 / 暂停")
        self.play_btn.setEnabled(media_ok)
        self.play_btn.setFixedSize(30, 30)
        self.play_btn.setIconSize(QSize(20, 20))
        self.play_btn.clicked.connect(self._play_or_pause)
        control_layout.addWidget(self.play_btn)

        self.next_btn = TransparentToolButton(_next_track_icon(20), card)
        self.next_btn.setToolTip("换一首")
        self.next_btn.setEnabled(media_ok)
        self.next_btn.setFixedSize(30, 30)
        self.next_btn.setIconSize(QSize(20, 20))
        self.next_btn.clicked.connect(self._play_next)
        control_layout.addWidget(self.next_btn)

        left_layout.addLayout(control_layout)
        card_layout.addLayout(left_layout, 1)

        self.cover_label = QLabel("无封面", card)
        self.cover_label.setFixedSize(120, 80)
        self.cover_label.setAlignment(Qt.AlignCenter)
        self.cover_label.setStyleSheet(
            "background-color: #F0F0F0; color: #999999; border-radius: 4px;"
        )
        card_layout.addWidget(self.cover_label)

        root.addWidget(card)

    def _ensure_player(self):
        """延迟创建 QMediaPlayer/QAudioOutput；失败时返回 False。"""
        if self._player is not None:
            return True
        if QMediaPlayer is None or QAudioOutput is None:
            return False
        self._player = QMediaPlayer(self)
        self._audio_output = QAudioOutput(self)
        self._player.setAudioOutput(self._audio_output)
        self._player.positionChanged.connect(self._on_position_changed)
        self._player.durationChanged.connect(self._on_duration_changed)
        self._player.playbackStateChanged.connect(self._on_state_changed)
        self._player.mediaStatusChanged.connect(self._on_media_status_changed)
        self._player.errorOccurred.connect(self._on_media_error)
        return True

    def _play_next(self):
        if not self._ensure_player():
            self.song_label.setText("当前环境缺少媒体播放组件，无法播放。")
            self.bvid_label.setText("")
            self.up_label.setText("")
            self.cover_label.setText("无封面")
            return
        self.song_label.setText("正在抽取歌切……")
        self.bvid_label.setText("")
        self.up_label.setText("")
        self.cover_label.setText("加载中…")
        self.cover_label.setPixmap(QPixmap())
        self._fetcher.fetch_and_play(exclude_bvid=self._bvid)
        self.loop_btn.setEnabled(True)
        self.play_btn.setEnabled(True)
        self.next_btn.setEnabled(True)

    def _on_audio_ready(self, path, title, up_name, cover_path):
        if self._player is None:
            return
        self._bvid = os.path.splitext(os.path.basename(path))[0]
        self._player.setSource(QUrl.fromLocalFile(path))
        display_title = title.strip() if title else self._bvid
        self.song_label.setText(display_title)
        self.song_label.adjustSize()
        self.song_label.updateGeometry()
        self.bvid_label.setText("BV：{}".format(self._bvid))
        self.up_label.setText("UP：{}".format(up_name or "未知"))
        self._load_cover(cover_path)
        self._player.play()
        self.playback_started.emit()

    def _load_cover(self, cover_path):
        if not cover_path or not os.path.exists(cover_path):
            self.cover_label.setText("无封面")
            self.cover_label.setPixmap(QPixmap())
            return
        pix = QPixmap(cover_path)
        if pix.isNull():
            self.cover_label.setText("无封面")
            self.cover_label.setPixmap(QPixmap())
            return
        scaled = pix.scaled(
            self.cover_label.size(),
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation,
        )
        self.cover_label.setPixmap(scaled)

    def _on_fetch_error(self, msg):
        self.song_label.setText(msg)
        self.bvid_label.setText("")
        self.up_label.setText("")
        self.cover_label.setText("无封面")
        self.cover_label.setPixmap(QPixmap())

    def _on_position_changed(self, pos):
        if self._user_seeking:
            return
        self.progress.setValue(pos)

    def _on_duration_changed(self, duration):
        self.progress.setRange(0, duration)

    def _on_state_changed(self, state):
        if state == QMediaPlayer.PlayingState:
            self.play_btn.setIcon(FluentIcon.PAUSE.icon())
        else:
            self.play_btn.setIcon(FluentIcon.PLAY_SOLID.icon())

    def _on_media_status_changed(self, status):
        if status != QMediaPlayer.MediaStatus.EndOfMedia or self._player is None:
            return
        if self._loop_mode:
            self._player.setPosition(0)
            self._player.play()
            self.playback_started.emit()
        else:
            self._play_next()

    def _on_media_error(self, error, error_string):
        self.song_label.setText("播放错误：{}".format(error_string))

    def _play_or_pause(self):
        if not self._ensure_player():
            return
        if self._player.playbackState() == QMediaPlayer.PlayingState:
            self._player.pause()
        else:
            if self._player.source().isEmpty():
                self._play_next()
            else:
                self._player.play()

    def _toggle_loop(self):
        self._loop_mode = not self._loop_mode
        self.loop_btn.setToolTip(
            "单曲循环：开" if self._loop_mode else "单曲循环：关"
        )
        self._update_loop_btn_visual()

    def _update_loop_btn_visual(self):
        if self._loop_mode:
            self.loop_btn.setStyleSheet(
                "QToolButton { background-color: #96B5DD; border: none; border-radius: 15px; }"
            )
        else:
            self.loop_btn.setStyleSheet(
                "QToolButton { background-color: transparent; border: none; }"
            )

    def eventFilter(self, obj, event):
        if obj is self.bvid_label:
            if (
                event.type() == QEvent.Type.MouseButtonPress
                and event.button() == Qt.MouseButton.RightButton
            ):
                self._copy_bvid()
            return False
        if obj is self.progress or (
            self.progress.handle is not None and obj is self.progress.handle
        ):
            et = event.type()
            if et == QEvent.Type.MouseButtonPress:
                self._user_seeking = True
            elif et == QEvent.Type.MouseButtonRelease:
                self._user_seeking = False
                if self._player is not None:
                    self._player.setPosition(self.progress.value())
            # 允许鼠标点击/拖动，继续屏蔽滚轮与键盘，避免误操作
            if et in (QEvent.Type.Wheel, QEvent.Type.KeyPress):
                return True
        return super().eventFilter(obj, event)

    def _copy_bvid(self):
        """右键 BV 号标签时：若已加载 BV 号则写入剪贴板并弹出 3.33 秒提示。"""
        if not self._bvid:
            return
        QApplication.clipboard().setText(self._bvid)
        self._show_copy_feedback()

    def _show_copy_feedback(self):
        """在雲磁带窗口底部居中显示已复制反馈，3.33 秒后自动消失。"""
        if not hasattr(self, "_copy_feedback"):
            self._copy_feedback = QLabel("✔️已复制 BV 号", self)
            self._copy_feedback.setStyleSheet(
                "QLabel { color: #96B5DD; background-color: rgba(255,255,255,220); "
                "border-radius: 8px; padding: 5px 12px; font-size: 12px; }"
            )
            self._copy_feedback.adjustSize()
        self._copy_feedback.move(
            (self.width() - self._copy_feedback.width()) // 2,
            10,
        )
        self._copy_feedback.show()
        self._copy_feedback.raise_()
        QTimer.singleShot(3330, self._copy_feedback.hide)

    def closeEvent(self, event):
        if self._player is not None:
            self._player.stop()
        event.accept()

    def keyPressEvent(self, event):
        # Esc 关闭当前窗口
        if event.key() == Qt.Key_Escape:
            self.close()
            return
        super().keyPressEvent(event)
