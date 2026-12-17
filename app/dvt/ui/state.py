"""Trạng thái chung: cài đặt, video đang mở, bộ chạy nền."""
from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from .. import config as C
from ..story.project import Project
from .runner import Runner


class State(QObject):
    project_changed = Signal()      # mở video khác
    data_changed = Signal(str)      # nội dung video đổi (tên phần: script, voice, images, sources, ...)
    cfg_changed = Signal()
    goto = Signal(str, dict)        # chuyển trang: tên trang, tham số (vd {"scene": 3})

    def __init__(self):
        super().__init__()
        self.cfg = C.load()
        self.project: Project | None = None
        self.runner = Runner(self)

    def open(self, p: Project | None) -> None:
        self.project = p
        self.project_changed.emit()

    def touch(self, part: str) -> None:
        if self.project:
            self.project.save()
        self.data_changed.emit(part)

    def save_cfg(self) -> None:
        C.save(self.cfg)
        self.cfg_changed.emit()
