"""Thư viện: mọi video đã làm, tạo video mới."""
from __future__ import annotations

import os
import shutil
import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QSpinBox, QStackedWidget, QVBoxLayout, QWidget)

from ...story import kinds as K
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
        outer = QVBoxLayout(self)
        outer.setSpacing(12)
        outer.addWidget(label("VIDEO MỚI", "Kicker"))
        self.engine = ChipGroup([("desk", K.DESK_NAME), ("media", K.ENGINE_NAME)])
        self.engine.set_value(cfg["content"].get("engine", "desk"))
        outer.addWidget(field("Loại video", self.engine,
                              f"{K.DESK_NAME}: phim tài liệu từ nguồn báo chí, ảnh minh hoạ do AI vẽ.\n"
                              f"{K.ENGINE_NAME}: dựng từ lời bình và ảnh, video thật của anh (tổng kết, giới thiệu, "
                              "phân tích số liệu...)."))
        self.pages = QStackedWidget()
        outer.addWidget(self.pages, 1)
        desk = QWidget()
        v = QVBoxLayout(desk)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        self.pages.addWidget(desk)
        self.pages.addWidget(self._media_form(cfg))
        self.engine.changed.connect(lambda *_: self._switch())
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
        v.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Tạo")
        bb.button(QDialogButtonBox.Ok).setObjectName("Primary")
        bb.button(QDialogButtonBox.Cancel).setText("Huỷ")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        outer.addWidget(bb)
        self._switch()

    # ------------------------------------------------ Video thuyết minh
    def _media_form(self, cfg) -> QWidget:
        from ...render.media import themes as T
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        self.m_title = QLineEdit()
        self.m_title.setPlaceholderText("Tên video, ví dụ: Tổng kết công tác Mặt trận năm 2026")
        v.addWidget(field("Tên video", self.m_title))
        row = QHBoxLayout()
        self.kind = QComboBox()
        allk = K.all_kinds()
        for g, gl in K.GROUPS.items():
            self.kind.addItem("— " + gl + " —", None)
            self.kind.model().item(self.kind.count() - 1).setEnabled(False)
            for k in K.order():
                if allk[k].get("group") == g:
                    self.kind.addItem(("★ " if allk[k].get("custom") else "") + allk[k]["label"], k)
        self.kind.setCurrentIndex(max(1, self.kind.findData(cfg["content"].get("kind", "tong_ket"))))
        self.kind.currentIndexChanged.connect(self._kind_changed)
        row.addWidget(field("Loại nội dung", self.kind), 1)
        self.theme = QComboBox()
        for k in T.order():
            self.theme.addItem(T.get(k).get("label", k), k)
        self.theme.currentIndexChanged.connect(self._theme_preview)
        row.addWidget(field("Mẫu giao diện", self.theme), 1)
        v.addLayout(row)
        self.kind_desc = label("", "Muted", True)
        v.addWidget(self.kind_desc)
        self.theme_pic = QLabel()
        self.theme_pic.setFixedHeight(150)
        self.theme_pic.setAlignment(Qt.AlignCenter)
        self.theme_pic.setStyleSheet("background:#000; border-radius:6px;")
        v.addWidget(self.theme_pic)
        self.theme_hint = label("", "Muted", True)
        v.addWidget(self.theme_hint)
        self.start = ChipGroup([("paste", "Dán lời bình có sẵn"), ("idea", "Từ ý tưởng, AI viết")])
        self.start.set_value("paste")
        self.start.changed.connect(lambda *_: self._start_changed())
        v.addWidget(field("Bắt đầu từ", self.start,
                          "Dán lời bình: giữ nguyên từng chữ anh viết, tool chỉ chia phần, chia cảnh.\n"
                          "Từ ý tưởng: AI viết lời bình từ chủ đề và nguồn anh đưa, anh sửa lại sau."))
        self.idea = QPlainTextEdit()
        self.idea.setPlaceholderText("Ý tưởng, nội dung chính, số liệu anh có…")
        self.idea.setFixedHeight(80)
        self.idea_box = field("Ý tưởng", self.idea)
        v.addWidget(self.idea_box)
        self.m_minutes = QSpinBox()
        self.m_minutes.setRange(1, 20)
        self.m_minutes.setSuffix(" phút")
        self.m_minutes.setValue(3)
        self.min_box = field("Độ dài dự kiến", self.m_minutes)
        v.addWidget(self.min_box)
        v.addStretch(1)
        self._kind_changed()
        self._start_changed()
        return w

    def _switch(self):
        media = self.engine.value() == "media"
        self.pages.setCurrentIndex(1 if media else 0)
        self.setMinimumHeight(640 if media else 0)
        if media:
            self._theme_preview()

    def _kind_changed(self, *_):
        k = K.get(self.kind.currentData() or "tong_ket")
        self.kind_desc.setText(k.get("desc", ""))
        i = self.theme.findData(k.get("theme", "do_vang"))
        if i >= 0:
            self.theme.setCurrentIndex(i)

    def _start_changed(self):
        idea = self.start.value() == "idea"
        self.idea_box.setVisible(idea)
        self.min_box.setVisible(idea)

    def _theme_preview(self, *_):
        from ...render.media import themes as T
        from ..media_preview import theme_frames, to_pixmap
        k = self.theme.currentData() or "do_vang"
        self.theme_hint.setText(T.get(k).get("hint", ""))
        try:
            import numpy as np
            f = theme_frames(k)
            pm = to_pixmap(np.hstack(f))
            self.theme_pic.setPixmap(pm.scaledToHeight(150, Qt.SmoothTransformation))
        except Exception as e:  # noqa: BLE001
            self.theme_pic.setText("Không xem trước được: " + str(e)[:80])

    def _preview(self):
        from ..common import show_mix_preview
        key = self.tpl.currentData() or ("case" if self.mode.value() == "case" else "economy")
        show_mix_preview(self, key, self.prev_btn)

    def values(self) -> dict:
        if self.engine.value() == "media":
            title = self.m_title.text().strip() or self.idea.toPlainText().strip().split("\n")[0][:90]
            return {"engine": "media", "title": title or "Video mới", "topic": self.idea.toPlainText().strip() or title,
                    "kind": self.kind.currentData() or "tong_ket", "theme": self.theme.currentData() or "do_vang",
                    "start": self.start.value() or "paste", "minutes": self.m_minutes.value()}
        topic = self.topic.toPlainText().strip()
        return {"engine": "desk", "topic": topic, "title": topic.split("\n")[0][:90] or "Video mới", "mode": self.mode.value(),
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
        if info.get("engine") == "media":
            kind = label(K.get(info.get("kind") or "tong_ket").get("label", "").upper()[:22], "Stamp")
        else:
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
        self.state.cfg["content"]["engine"] = v["engine"]
        if v["engine"] == "media":
            self.state.cfg["content"]["kind"] = v["kind"]
            self.state.save_cfg()
            kind = K.get(v["kind"])
            p = Project.create(v["title"], "media", engine="media")
            p.data.update({"topic": v["topic"], "kind": v["kind"], "theme": v["theme"], "start": v["start"],
                           "minutes": v["minutes"], "read_headings": True,
                           "subtitles": bool(kind.get("subtitles")), "music_mood": kind.get("music", "trang_trong")})
            p.save()
            self.state.open(p)
            self.state.goto.emit("narr", {})
            return
        self.state.save_cfg()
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
        if self.state.project.engine == "media":
            page = {"topic": "narr", "script": "scenes", "voice": "media", "images": "media", "draft": "timeline",
                    "render": "export", "done": "export"}.get(st, "narr")
            self.state.goto.emit(page, {})
            return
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
