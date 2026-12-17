"""Khung chung của các trang: tiêu đề, lời dẫn, chỗ báo khi chưa mở video nào."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton, QStackedLayout, QVBoxLayout,
                               QWidget)


def label(text: str, obj: str = "", wrap: bool = False) -> QLabel:
    lb = QLabel(text)
    if obj:
        lb.setObjectName(obj)
    lb.setWordWrap(wrap)
    return lb


def button(text: str, obj: str = "", slot=None, tip: str = "") -> QPushButton:
    b = QPushButton(text)
    if obj:
        b.setObjectName(obj)
    if slot:
        b.clicked.connect(slot)
    if tip:
        b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    return b


def hline() -> QFrame:
    f = QFrame()
    f.setFrameShape(QFrame.HLine)
    f.setStyleSheet("color: #33363d;")
    return f


def thumb(path: str, w: int, h: int) -> QPixmap:
    if path and os.path.exists(path):
        pm = QPixmap(path)
        if not pm.isNull():
            return pm.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation).copy(0, 0, w, h)
    pm = QPixmap(w, h)
    pm.fill(Qt.black)
    return pm


def ask(parent, title: str, text: str) -> bool:
    return QMessageBox.question(parent, title, text, QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes


def info(parent, title: str, text: str) -> None:
    QMessageBox.information(parent, title, text)


class Page(QWidget):
    """Trang có tiêu đề. need_project=True: khi chưa mở video thì hiện lời nhắc."""
    need_project = True

    def __init__(self, state, kicker: str, title: str, sub: str = ""):
        super().__init__()
        self.state = state
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 20, 28, 14)
        outer.setSpacing(10)
        head = QHBoxLayout()
        tv = QVBoxLayout()
        tv.setSpacing(2)
        tv.addWidget(label(kicker.upper(), "Kicker"))
        self.title_lbl = label(title, "H1")
        tv.addWidget(self.title_lbl)
        if sub:
            self.sub_lbl = label(sub, "Muted", True)
            tv.addWidget(self.sub_lbl)
        head.addLayout(tv, 1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        head.addLayout(self.actions)
        outer.addLayout(head)
        self.stack = QStackedLayout()
        outer.addLayout(self.stack, 1)
        self.body = QWidget()
        self.lay = QVBoxLayout(self.body)
        self.lay.setContentsMargins(0, 6, 0, 0)
        self.lay.setSpacing(10)
        self.stack.addWidget(self.body)
        empty = QWidget()
        ev = QVBoxLayout(empty)
        ev.addStretch(1)
        msg = label("Anh mở hoặc tạo một video ở trang Thư viện trước.", "Muted")
        msg.setAlignment(Qt.AlignCenter)
        ev.addWidget(msg)
        go = button("Mở Thư viện", "Gold", lambda: state.goto.emit("library", {}))
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(go)
        row.addStretch(1)
        ev.addLayout(row)
        ev.addStretch(2)
        self.stack.addWidget(empty)
        state.project_changed.connect(self._on_project)
        state.data_changed.connect(self._on_data)

    @property
    def p(self):
        return self.state.project

    def _on_project(self):
        if self.need_project:
            self.stack.setCurrentIndex(0 if self.p else 1)
        if self.p or not self.need_project:
            self.reload()

    def _on_data(self, part: str):
        if self.p and self.isVisible():
            self.on_data(part)

    def showEvent(self, e):
        if self.need_project:
            self.stack.setCurrentIndex(0 if self.p else 1)
        if self.p or not self.need_project:
            self.reload()
        super().showEvent(e)

    # các trang con ghi đè
    def reload(self):
        pass

    def on_data(self, part: str):
        pass

    def run(self, name: str, fn, label_: str = "") -> bool:
        ok = self.state.runner.run(name, fn, label_)
        if not ok:
            info(self, "Đang bận", "Đang có một việc chạy. Anh đợi xong hoặc bấm Dừng ở thanh dưới.")
        return ok
