"""Ảnh cho từng cảnh: ảnh của anh, ảnh trong kho, hoặc ảnh minh hoạ AI vẽ (không vẽ mặt người thật)."""
from __future__ import annotations

import os
import shutil

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from ...engines import models as M
from ...pipeline import ensure_photo_slot
from ..base import Page, button, label, thumb
from ..widgets import scroll_page
from .assets import PickImage


class SceneImage(QFrame):
    def __init__(self, page, i: int, sc: dict):
        super().__init__()
        self.setObjectName("Card")
        self.page, self.i, self.sc = page, i, sc
        self.sid = sc.get("id", str(i))
        h = QHBoxLayout(self)
        h.setContentsMargins(12, 10, 12, 10)
        self.pic = QLabel()
        self.pic.setFixedSize(224, 140)
        h.addWidget(self.pic)
        v = QVBoxLayout()
        v.addWidget(label(f"Cảnh {i + 1}: {sc.get('title', '')}", "H2"))
        need = sc.get("image_need") or ""
        if need:
            v.addWidget(label("Gợi ý: " + need, "Muted", True))
        self.prompt = QLineEdit(sc.get("image_prompt", ""))
        self.prompt.setPlaceholderText("Mô tả ảnh minh hoạ cho AI vẽ (tiếng Anh). Để trống nếu cảnh không cần ảnh.")
        self.prompt.editingFinished.connect(self.save_prompt)
        v.addWidget(self.prompt)
        row = QHBoxLayout()
        self.credit = QLineEdit()
        self.credit.setPlaceholderText("Nguồn ảnh (bắt buộc với ảnh không phải AI vẽ)")
        self.credit.editingFinished.connect(self.save_credit)
        row.addWidget(self.credit, 2)
        self.url = QLineEdit()
        self.url.setPlaceholderText("Link nguồn")
        self.url.editingFinished.connect(self.save_credit)
        row.addWidget(self.url, 1)
        v.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(button("Ảnh từ máy", "", self.from_disk))
        row.addWidget(button("Từ kho", "", self.from_lib))
        row.addWidget(button("AI vẽ", "Gold", self.ai))
        row.addWidget(button("Bỏ ảnh", "Danger", self.clear))
        row.addStretch(1)
        self.tag = label("", "Badge")
        row.addWidget(self.tag)
        v.addLayout(row)
        h.addLayout(v, 1)
        self.refresh()

    @property
    def p(self):
        return self.page.p

    def refresh(self):
        im = self.p.image_for(self.sid) or {}
        path = im.get("path", "")
        self.pic.setPixmap(thumb(path, 224, 140))
        self.credit.setText(im.get("credit", ""))
        self.url.setText(im.get("source_url", ""))
        self.credit.setEnabled(bool(path) and not im.get("ai"))
        self.url.setEnabled(bool(path) and not im.get("ai"))
        if path and os.path.exists(path):
            self.tag.setText("Ảnh AI minh hoạ" if im.get("ai") else ("Ảnh của anh" if im.get("credit") else
                                                                     "Chưa ghi nguồn"))
            self.tag.setObjectName("Badge" if im.get("ai") or im.get("credit") else "BadgeOn")
        else:
            self.tag.setText("AI sẽ vẽ" if self.sc.get("image_prompt") else "Không dùng ảnh")
            self.tag.setObjectName("Badge")
        self.tag.style().unpolish(self.tag)
        self.tag.style().polish(self.tag)

    def save_prompt(self):
        self.sc["image_prompt"] = self.prompt.text().strip()
        self.page.state.touch("images")
        self.refresh()

    def save_credit(self):
        im = self.p.image_for(self.sid)
        if im and not im.get("ai"):
            im["credit"] = self.credit.text().strip()
            im["source_url"] = self.url.text().strip()
            self.page.state.touch("images")
            self.refresh()

    def _set(self, src: str, credit: str = "", url: str = ""):
        d = self.p.sub("images")
        dst = os.path.join(d, f"user_{self.sid}{os.path.splitext(src)[1].lower()}")
        if os.path.abspath(src) != os.path.abspath(dst):
            shutil.copy2(src, dst)
        self.p.set_image(self.sid, dst, credit=credit, source_url=url)
        ensure_photo_slot(self.sc)
        self.page.state.touch("images")
        self.refresh()

    def from_disk(self):
        f, _ = QFileDialog.getOpenFileName(self, "Chọn ảnh", "", "Ảnh (*.png *.jpg *.jpeg *.webp)")
        if f:
            self._set(f)

    def from_lib(self):
        d = PickImage(self)
        if d.exec():
            it = d.chosen()
            if it:
                self._set(it["path"], it.get("credit", ""), it.get("url", ""))

    def ai(self):
        self.save_prompt()
        if not self.sc.get("image_prompt"):
            self.prompt.setFocus()
            return
        sid = self.sid
        self.page.run("image_one", lambda st: st.images(only=[sid], force=True), "AI vẽ ảnh")

    def clear(self):
        self.p.data.get("images", {}).pop(self.sid, None)
        self.page.state.touch("images")
        self.refresh()


class ImagesPage(Page):
    def __init__(self, state):
        super().__init__(state, "Bước 4", "Ảnh cho cảnh",
                         "Ảnh thật cần ghi nguồn. Ảnh AI chỉ là minh hoạ: không vẽ mặt người thật, và màn hình cuối "
                         "tự ghi “Ảnh minh hoạ do AI tạo”.")
        self.actions.addWidget(button("AI vẽ các ảnh còn thiếu", "Primary", self.fill_all))
        self.actions.addWidget(button("Sang dựng nháp  →", "Gold", lambda: self.state.goto.emit("timeline", {})))
        self.note = label("", "Muted")
        self.lay.addWidget(self.note)
        self.inner = QWidget()
        self.grid = QVBoxLayout(self.inner)
        self.grid.setSpacing(10)
        self.lay.addWidget(scroll_page(self.inner), 1)
        self.cards = []
        state.runner.finished.connect(lambda n, r: self.reload() if n in ("images", "image_one") else None)
        state.runner.event.connect(self._ev)

    def _ev(self, kind, d):
        if kind == "image":
            for c in self.cards:
                if c.sid == d.get("scene"):
                    c.refresh()

    def reload(self):
        while self.grid.count():
            it = self.grid.takeAt(0)
            if it.widget():
                it.widget().hide()
                it.widget().setParent(None)
                it.widget().deleteLater()
        self.cards = [SceneImage(self, i, sc) for i, sc in enumerate(self.p.scenes)]
        for c in self.cards:
            self.grid.addWidget(c)
        self.grid.addStretch(1)
        self.note.setText("" if M.is_installed(self.state.cfg["image"].get("engine") or "sdxl_turbo") else
                          "Lần đầu AI vẽ sẽ tự tải bộ vẽ SDXL Turbo (khoảng 3,5 GB). Mỗi ảnh mất khoảng 20–60 giây "
                          "trên máy của anh.")
        if not self.p.scenes:
            self.grid.insertWidget(0, label("Chưa có kịch bản.", "Muted"))

    def fill_all(self):
        self.run("images", lambda st: st.images(), "AI vẽ ảnh")


_ = (Qt, QGridLayout)
