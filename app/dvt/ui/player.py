"""Một trình phát âm thanh dùng chung: phát cả tệp, hoặc một đoạn từ giây a tới giây b."""
from __future__ import annotations

from PySide6.QtCore import QObject, QUrl


class Player(QObject):
    _inst = None

    @classmethod
    def get(cls):
        if cls._inst is None:
            cls._inst = Player()
        return cls._inst

    def __init__(self):
        super().__init__()
        self.ok = False
        self.end = None
        try:
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
            self.mp = QMediaPlayer(self)
            self.out = QAudioOutput(self)
            self.mp.setAudioOutput(self.out)
            self.mp.positionChanged.connect(self._pos)
            self.ok = True
        except Exception:  # noqa: BLE001
            self.mp = None

    def play(self, path: str, start: float = 0.0, end: float | None = None):
        if not self.ok:
            return
        self.mp.stop()
        self.end = end
        self.mp.setSource(QUrl.fromLocalFile(path))
        self.mp.setPosition(int(start * 1000))
        self.mp.play()

    def stop(self):
        if self.ok:
            self.mp.stop()

    def _pos(self, ms):
        if self.end is not None and ms / 1000 >= self.end:
            self.mp.pause()
            self.end = None
