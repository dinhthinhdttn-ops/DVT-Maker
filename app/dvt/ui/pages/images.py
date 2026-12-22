"""Ảnh cho từng cảnh: ảnh của anh, ảnh trong kho, hoặc ảnh minh hoạ AI vẽ (không vẽ mặt người thật)."""
from __future__ import annotations

import os
import shutil

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QDialog, QDialogButtonBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QRadioButton, QSlider, QVBoxLayout, QWidget)

from ...engines import models as M
from ...pipeline import ensure_photo_slot
from ...story import styles as S
from ..base import Page, button, label, thumb
from ..widgets import scroll_page
from .assets import PickImage


class MarkCanvas(QLabel):
    """Ảnh thu nhỏ, bấm vào chỗ cần khoanh hoặc gạch chân."""

    def __init__(self, path: str, mark: dict):
        super().__init__()
        self.src = QPixmap(path)
        self.pm = self.src.scaled(760, 460, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.setFixedSize(self.pm.size())
        self.mark = mark
        self.setCursor(Qt.CrossCursor)

    def mousePressEvent(self, e):
        self.mark["x"] = max(0.0, min(1.0, e.position().x() / self.pm.width()))
        self.mark["y"] = max(0.0, min(1.0, e.position().y() / self.pm.height()))
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.drawPixmap(0, 0, self.pm)
        if self.mark.get("x") is None or self.mark.get("kind") == "none":
            return
        x, y = self.mark["x"] * self.pm.width(), self.mark["y"] * self.pm.height()
        p.setPen(QPen(QColor(215, 30, 30), 4))
        if self.mark.get("kind") == "underline":
            w = self.mark.get("w", 0.3) * self.pm.width()
            p.drawLine(QPointF(x - w / 2, y), QPointF(x + w / 2, y - 2))
        else:
            r = min(self.pm.width(), self.pm.height()) * 0.12
            p.drawEllipse(QPointF(x, y), r, r * 0.8)


class MarkDialog(QDialog):
    """Khoanh đỏ hoặc gạch chân một chi tiết trên ảnh: camera zoom vào chỗ đó rồi nét đỏ vẽ ra dần."""

    def __init__(self, parent, path: str, sc: dict):
        super().__init__(parent)
        self.setWindowTitle("Đánh dấu chi tiết trên ảnh")
        self.sc = sc
        if sc.get("underline"):
            u = sc["underline"]
            self.mark = {"kind": "underline", "x": u[0], "y": u[1], "w": u[2] if len(u) > 2 else 0.3}
        elif sc.get("circle"):
            self.mark = {"kind": "circle", "x": sc["circle"][0], "y": sc["circle"][1], "w": 0.3}
        else:
            f = sc.get("focus") or [None, None]
            self.mark = {"kind": "circle", "x": f[0], "y": f[1], "w": 0.3}
        v = QVBoxLayout(self)
        v.addWidget(label("Bấm vào chỗ cần nhấn mạnh. Khi dựng, camera từ từ zoom vào đúng chỗ đó rồi khoanh hoặc "
                          "gạch chân bằng nét đỏ. Cảnh sẽ chuyển sang khung “Ảnh lớn chuyển động chậm”.", "Muted", True))
        self.canvas = MarkCanvas(path, self.mark)
        v.addWidget(self.canvas, 0, Qt.AlignCenter)
        row = QHBoxLayout()
        self.grp = QButtonGroup(self)
        for k, t in (("circle", "Khoanh đỏ"), ("underline", "Gạch chân"), ("zoom", "Chỉ zoom vào"),
                     ("none", "Bỏ đánh dấu")):
            rb = QRadioButton(t)
            rb.setChecked(self.mark["kind"] == k)
            rb.toggled.connect(lambda on, k=k: on and self._kind(k))
            self.grp.addButton(rb)
            row.addWidget(rb)
        row.addStretch(1)
        row.addWidget(QLabel("Độ dài gạch"))
        self.wid = QSlider(Qt.Horizontal)
        self.wid.setRange(5, 90)
        self.wid.setValue(int(self.mark.get("w", 0.3) * 100))
        self.wid.valueChanged.connect(self._width)
        row.addWidget(self.wid)
        v.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _kind(self, k):
        self.mark["kind"] = k
        self.canvas.update()

    def _width(self, n):
        self.mark["w"] = n / 100
        self.canvas.update()

    def apply(self):
        sc, m = self.sc, self.mark
        sc.pop("circle", None)
        sc.pop("underline", None)
        if m["kind"] == "none" or m.get("x") is None:
            sc.pop("focus", None)
            return
        sc["focus"] = [round(m["x"], 3), round(m["y"], 3)]
        if m["kind"] == "circle":
            sc["circle"] = [round(m["x"], 3), round(m["y"], 3)]
        elif m["kind"] == "underline":
            sc["underline"] = [round(m["x"], 3), round(m["y"], 3), round(m.get("w", 0.3), 3)]
        sc["frame"] = "photo"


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
        row.addWidget(button("Đánh dấu", "", self.mark, "Khoanh đỏ, gạch chân hoặc zoom vào một chi tiết trên ảnh"))
        row.addWidget(button("Bỏ ảnh", "Danger", self.clear))
        row.addStretch(1)
        self.tag = label("", "Badge")
        row.addWidget(self.tag)
        v.addLayout(row)
        self.warn = label("", "Warn", True)
        self.warn.setVisible(False)
        v.addWidget(self.warn)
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
        real = bool(path) and not im.get("ai")
        warns = S.photo_warnings(im.get("credit", "") if real else "", im.get("source_url", "") if real else "",
                                 self.sc.get("image_need", ""), self.sc.get("image_prompt", ""))
        mk = "Khoanh đỏ" if self.sc.get("circle") else "Gạch chân" if self.sc.get("underline") else ""
        if mk and path:
            warns.append(f"Đã đánh dấu: {mk} chi tiết trên ảnh.")
        self.warn.setText("\n".join("⚠ " + w if not w.startswith("Đã") else "✓ " + w for w in warns))
        self.warn.setVisible(bool(warns))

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

    def mark(self):
        im = self.p.image_for(self.sid) or {}
        path = im.get("path", "")
        if not path or not os.path.exists(path):
            from ..base import info
            info(self, "Chưa có ảnh", "Anh chọn ảnh cho cảnh trước, rồi đánh dấu chi tiết.")
            return
        d = MarkDialog(self, path, self.sc)
        if d.exec():
            self.p.snapshot()
            d.apply()
            self.page.state.touch("script")
            self.refresh()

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
            w = it.widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()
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
