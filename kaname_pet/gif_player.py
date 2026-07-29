# -*- coding: utf-8 -*-
"""GIF 播放器：基于 QMovie 提取帧序列，支持镜像、翻转与循环。"""

from PySide6.QtCore import QObject, QTimer, Signal, Qt
from PySide6.QtGui import QMovie, QPixmap

class GifPlayer(QObject):
    frame_ready = Signal(QPixmap)
    finished = Signal()

    def __init__(
        self, path, mirrored=False, flipped=False, scale=1.0, parent=None, pingpong=False
    ):
        super().__init__(parent)
        self._frames = []
        movie = QMovie(path)
        movie.start()
        count = movie.frameCount()
        for i in range(count):
            movie.jumpToFrame(i)
            pix = movie.currentPixmap()
            if pix.isNull():
                continue
            if mirrored or flipped:
                pix = QPixmap.fromImage(pix.toImage().mirrored(mirrored, flipped))
            if scale != 1.0:
                pix = pix.scaled(
                    pix.size() * scale,
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation,
                )
            delay = max(movie.nextFrameDelay(), 20)
            self._frames.append((pix, delay))
        movie.stop()
        movie.deleteLater()

        self._index = 0
        self._loops_done = 0
        self._target_loops = 0  # 0 = 无限循环
        # pingpong：循环时先正放一次再倒放一次；仅当帧数>=2时生效，避免单帧抖动
        self._pingpong = pingpong and len(self._frames) >= 2
        self._direction = 1
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._advance)

    @property
    def is_empty(self):
        return not self._frames

    @property
    def frame_size(self):
        return self._frames[0][0].size() if self._frames else None

    def play(self, loops=0):
        """loops=0 无限循环；loops=N 播放 N 次后发出 finished。"""
        if self.is_empty:
            return
        self._target_loops = loops
        self._loops_done = 0
        self._index = 0
        self._direction = 1
        self._show_current()

    def show_frame(self, index):
        """定格在指定帧静态显示（停止播放计时器）。"""
        if self.is_empty:
            return
        self._timer.stop()
        self._index = max(0, min(index, len(self._frames) - 1))
        self.frame_ready.emit(self._frames[self._index][0])

    def stop(self):
        self._timer.stop()

    def _show_current(self):
        pix, delay = self._frames[self._index]
        self.frame_ready.emit(pix)
        self._timer.start(delay)

    def _advance(self):
        if self._pingpong:
            self._index += self._direction
            if self._index >= len(self._frames):
                # 到达末尾，转向倒放
                self._index = max(0, len(self._frames) - 2)
                self._direction = -1
            elif self._index < 0:
                # 回到开头，转向正放，一个完整来回计一次 loop
                self._index = min(1, len(self._frames) - 1)
                self._direction = 1
                self._loops_done += 1
                if self._target_loops > 0 and self._loops_done >= self._target_loops:
                    self.finished.emit()
                    return
        else:
            self._index += 1
            if self._index >= len(self._frames):
                self._index = 0
                self._loops_done += 1
                if self._target_loops > 0 and self._loops_done >= self._target_loops:
                    self.finished.emit()
                    return
        self._show_current()


