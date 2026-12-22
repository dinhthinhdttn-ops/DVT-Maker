"""Thư viện: mọi video đã làm, tạo video mới."""
from __future__ import annotations

import os
import shutil
import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QSpinBox, QVBoxLayout, QWidget)

from ...story import styles as S
from ...story.project import STAGE_LABELS, STAGES, Project
from ..base import Page, ask, button, label, thumb
from ..common import open_path
from ..widgets import ChipGroup, FlowLayout, field, scroll_page


class NewDialog(QDialog):
    def __init__(self, parent, cfg):
        super().__init__(parent)
        self.setWindowTitle("Video mới")
        self.setMinimumWidth(560)
        v = QVBoxLayout(self)
        v.setSpacing(12)
        v.addWidget(label("MỞ HỒ SƠ MỚI", "Kicker"))
        self.topic = QPlainTextEdit()
        self.topic.setPlaceholderText("Chủ đề hoặc ý tưởng. Ví dụ: Vụ lừa đảo tiền ảo 1.000 tỷ ở TP.HCM năm 2023")
        self.topic.setFixedHeight(90)
        v.addWidget(field("Chủ đề", self.topic))
        self.mode = ChipGroup([("case", "Vụ án"), ("analysis", "Phân tích")])
        self.mode.set_value(cfg["content"].get("mode", "case"))
        v.addWidget(field("Kiểu video", self.mode,
                          "Vụ án: kể lại vụ đã có bản án, bám nguồn báo chí.\n"
                          "Phân tích: giải thích một hiện tượng, sự kiện, số liệu."))
        row = QHBoxLayout()
        self.minutes = QSpinBox()
        self.minutes.setRange(3, 10)
        self.minutes.setSuffix(" phút")
        self.minutes.setValue(int(cfg["content"].get("minutes", 5)))
        row.addWidget(field("Độ dài", self.minutes))
        self.tpl = QComboBox()
        self.tpl.addItem("Tự chọn theo kiểu video", "")
        S.register_custom_mixes(cfg)
        for k in S.MIX_ORDER:
            self.tpl.addItem(("★ " if S.MIXES[k].get("custom") else "") + S.MIXES[k]["label"], k)
        tw = QWidget()
        th = QHBoxLayout(tw)
        th.setContentsMargins(0, 0, 0, 0)
        th.addWidget(self.tpl, 1)
        self.prev_btn = button("▶ Xem thử", "", self._preview, "Xem video mẫu của mẫu phối này")
        th.addWidget(self.prev_btn)
        row.addWidget(field("Mẫu phối cảnh", tw, "Mỗi mẫu dùng một bộ kiểu dựng hợp với đề tài."))
        self.tone = QComboBox()
        for k in S.TONE_ORDER:
            self.tone.addItem(S.label("tone", k), k)
        self.tone.setCurrentIndex(max(0, self.tone.findData(cfg["content"].get("tone", "night_lamp"))))
        row.addWidget(field("Tông màu chính", self.tone))
        v.addLayout(row)
        self.links = QPlainTextEdit()
        self.links.setPlaceholderText("Dán link bài báo, mỗi dòng một link (có thể bỏ trống, AI sẽ tự tìm)")
        self.links.setFixedHeight(80)
        v.addWidget(field("Link nguồn", self.links))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Tạo")
        bb.button(QDialogButtonBox.Ok).setObjectName("Primary")
        bb.button(QDialogButtonBox.Cancel).setText("Huỷ")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _preview(self):
        from ..common import show_mix_preview
        key = self.tpl.currentData() or ("case" if self.mode.value() == "case" else "economy")
        show_mix_preview(self, key, self.prev_btn)

    def values(self) -> dict:
        topic = self.topic.toPlainText().strip()
        return {"topic": topic, "title": topic.split("\n")[0][:90] or "Video mới", "mode": self.mode.value(),
                "minutes": self.minutes.value(), "template": self.tpl.currentData(), "tone": self.tone.currentData(),
                "links": [x.strip() for x in self.links.toPlainText().splitlines() if x.strip().startswith("http")]}


class Folder(QFrame):
    """Một video trong thư viện, trông như một bìa hồ sơ."""

    def __init__(self, page, info: dict):
        super().__init__()
        self.setObjectName("Folder")
        self.setCursor(Qt.PointingHandCursor)
        self.page, self.info = page, info
        self.setFixedWidth(270)
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 10, 10, 10)
        v.setSpacing(6)
        pic = QLabel()
        pic.setPixmap(thumb(info.get("thumb", ""), 250, 140))
        pic.setFixedSize(250, 140)
        v.addWidget(pic)
        t = label(info["title"], "H2", True)
        t.setMaximumHeight(52)
        v.addWidget(t)
        row = QHBoxLayout()
        kind = label("VỤ ÁN" if info.get("mode") == "case" else "PHÂN TÍCH", "Stamp")
        row.addWidget(kind)
        st = info.get("stage") or "topic"
        b = label(STAGE_LABELS.get(st, st), "BadgeDone" if st == "done" else "Badge")
        row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        when = time.strftime("%d/%m/%Y %H:%M", time.localtime(info.get("updated") or 0))
        v.addWidget(label("Sửa lần cuối " + when, "Muted"))
        row2 = QHBoxLayout()
        row2.addWidget(button("Mở", "Gold", lambda: page.open_project(info["folder"])))
        if info.get("video") and os.path.exists(info["video"]):
            row2.addWidget(button("Xem video", "", lambda: open_path(info["video"])))
        row2.addStretch(1)
        row2.addWidget(button("Xoá", "Danger", lambda: page.delete(info)))
        v.addLayout(row2)

    def mouseDoubleClickEvent(self, e):
        self.page.open_project(self.info["folder"])


class LibraryPage(Page):
    need_project = False

    def __init__(self, state):
        super().__init__(state, "Thư viện", "Các hồ sơ video",
                         "Mỗi video là một hồ sơ: nguồn, kịch bản, giọng, ảnh và bản dựng đều lưu lại để sửa tiếp.")
        self.actions.addWidget(button("＋  Video mới", "Primary", self.new))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Tìm theo tên…")
        self.search.textChanged.connect(self.reload)
        self.lay.addWidget(self.search)
        self.inner = QWidget()
        self.flow = FlowLayout(self.inner, 14)
        self.lay.addWidget(scroll_page(self.inner), 1)
        self.empty = label("Chưa có video nào. Bấm “Video mới” để bắt đầu.", "Muted")
        self.lay.addWidget(self.empty)

    def reload(self):
        while self.flow.count():
            it = self.flow.takeAt(0)
            if it and it.widget():
                w = it.widget()
                w.hide()
                w.setParent(None)
                w.deleteLater()
        q = self.search.text().strip().lower()
        items = [x for x in Project.list_all() if q in x["title"].lower()]
        for x in items:
            self.flow.addWidget(Folder(self, x))
        self.empty.setVisible(not items)

    def new(self):
        d = NewDialog(self, self.state.cfg)
        if d.exec() != QDialog.Accepted:
            return
        v = d.values()
        if not v["topic"]:
            return
        p = Project.create(v["title"], v["mode"])
        p.data.update({"topic": v["topic"], "minutes": v["minutes"], "template": v["template"], "tone": v["tone"]})
        p.data["inputs"]["links"] = v["links"]
        p.save()
        self.state.open(p)
        self.state.goto.emit("topic", {})

    def open_project(self, folder: str):
        try:
            self.state.open(Project.open(folder))
        except Exception as e:  # noqa: BLE001
            from ..base import info
            info(self, "Không mở được", str(e))
            return
        st = self.state.project.data.get("stage", "topic")
        page = {"topic": "topic", "research": "script", "script": "script", "voice": "timeline",
                "images": "timeline", "draft": "timeline", "render": "export", "done": "export"}.get(st, "topic")
        self.state.goto.emit(page, {})

    def delete(self, info: dict):
        if not ask(self, "Xoá video", f"Xoá hẳn hồ sơ “{info['title']}”? Video đã xuất trong thư mục Videos vẫn giữ."):
            return
        if self.state.project and os.path.samefile(self.state.project.folder, info["folder"]):
            self.state.open(None)
        shutil.rmtree(info["folder"], ignore_errors=True)
        self.reload()


_ = STAGES
