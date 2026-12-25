"""Các trang riêng của Video thuyết minh: Lời bình, Cảnh và bìa, Ảnh và video (kèm màn duyệt ghép ảnh)."""
from __future__ import annotations

import copy
import os
import re
import zipfile

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu,
                               QMessageBox, QPlainTextEdit, QScrollArea, QSpinBox, QSplitter, QStackedWidget,
                               QTableWidget, QTableWidgetItem, QTabWidget, QToolButton, QVBoxLayout, QWidget)

from ...story import kinds as K
from ..base import Page, ask, button, info, label
from ..widgets import ChipGroup, FieldGrid, FlowLayout, field, scroll_page

TEXT_FILTER = "Lời bình (*.docx *.txt *.md)"
# cột sửa được của từng loại khối (khoá trong dữ liệu, tên cột)
SCHEMA = {
    "danh_sach": [("text", "Chữ")], "quy_trinh": [("text", "Bước")], "so_do_quan_he": [("text", "Ô")],
    "uu_nhuoc": [("text", "Chữ"), ("kind", "uu hoặc nhuoc")],
    "nhan_qua": [("text", "Chữ"), ("role", "nguyen_nhan hoặc ket_qua")],
    "dong_thoi_gian": [("label", "Mốc"), ("text", "Sự việc")],
    "so_sanh": [("title", "Bên"), ("value", "Số"), ("label", "Ghi chú")],
    "hoi_dap": [("q", "Hỏi"), ("a", "Đáp")], "trich_dan": [("text", "Lời trích"), ("who", "Người nói")],
}


def read_docx(path: str) -> str:
    """Đọc chữ trong tệp Word (.docx), giữ xuống dòng theo đoạn. Không cần cài thêm thư viện."""
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode("utf-8", "ignore")
    paras = []
    for p in re.findall(r"<w:p[ >].*?</w:p>", xml, flags=re.S):
        p = re.sub(r"<w:tab/>", "\t", p)
        p = re.sub(r"<w:br/>", "\n", p)
        t = "".join(re.findall(r"<w:t(?: [^>]*)?>(.*?)</w:t>", p, flags=re.S))
        t = (t.replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').replace("&apos;", "'")
             .replace("&amp;", "&"))
        paras.append(t)
    return "\n".join(paras).strip()


def kind_combo(cur: str) -> QComboBox:
    cb = QComboBox()
    allk = K.all_kinds()
    for g, gl in K.GROUPS.items():
        cb.addItem("— " + gl + " —", None)
        cb.model().item(cb.count() - 1).setEnabled(False)
        for k in K.order():
            if allk[k].get("group") == g:
                cb.addItem(("★ " if allk[k].get("custom") else "") + allk[k]["label"], k)
    cb.setCurrentIndex(max(1, cb.findData(cur)))
    return cb


def theme_combo(cur: str) -> QComboBox:
    from ...render.media import themes as T
    cb = QComboBox()
    for k in T.order():
        cb.addItem(("★ " if T.get(k).get("custom") else "") + T.get(k).get("label", k), k)
    cb.setCurrentIndex(max(0, cb.findData(cur)))
    return cb


# ====================================================================== 1. Lời bình
class NarrationPage(Page):
    def __init__(self, state):
        super().__init__(state, "Bước 1", "Lời bình",
                         "Dán lời bình có sẵn: tool giữ nguyên từng chữ, chỉ chia phần, chia câu, chia cảnh và tìm số "
                         "liệu để hiện lên màn hình. Hoặc đưa ý tưởng để AI viết, anh sửa lại.")
        self.go_btn = button("Tách lời bình", "Primary", self.split_now)
        self.actions.addWidget(self.go_btn)
        self.actions.addWidget(button("Sang Cảnh và bìa  →", "Gold", lambda: self.state.goto.emit("scenes", {})))
        inner = QWidget()
        v = QVBoxLayout(inner)
        v.setContentsMargins(0, 0, 8, 0)
        grid = FieldGrid(3, 220)
        self.kind = kind_combo("tong_ket")
        self.kind.currentIndexChanged.connect(self._kind)
        grid.add(field("Loại nội dung", self.kind))
        self.theme = theme_combo("do_vang")
        self.theme.currentIndexChanged.connect(self._theme)
        grid.add(field("Mẫu giao diện", self.theme))
        opts = QWidget()
        ov = QVBoxLayout(opts)
        ov.setContentsMargins(0, 0, 0, 0)
        self.subs = QCheckBox("Có phụ đề trên video")
        self.subs.toggled.connect(lambda b: self._set("subtitles", b))
        self.heads = QCheckBox("Đọc cả tiêu đề phần")
        self.heads.toggled.connect(lambda b: self._set("read_headings", b))
        self.use_ai = QCheckBox("AI gợi ý chia cảnh (không đổi chữ)")
        self.use_ai.setChecked(True)
        for w in (self.subs, self.heads, self.use_ai):
            ov.addWidget(w)
        grid.add(opts)
        v.addWidget(grid)
        cr = QHBoxLayout()
        cr.addWidget(button("Lưu loại nội dung của tôi…", "", self.save_kind,
                            "Lưu loại đang chọn kèm quy tắc, mẫu, phụ đề của anh thành loại riêng, dùng lại về sau"))
        cr.addWidget(button("Mẫu giao diện của tôi…", "", self.save_theme,
                            "Tạo mẫu riêng từ mẫu đang chọn: đổi màu nhấn, màu nền, kiểu chữ"))
        cr.addStretch(1)
        v.addLayout(cr)
        self.kind_desc = label("", "Muted", True)
        v.addWidget(self.kind_desc)
        self.theme_pic = QLabel()
        self.theme_pic.setFixedHeight(120)
        self.theme_pic.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        v.addWidget(self.theme_pic)
        self.start = ChipGroup([("paste", "Dán lời bình có sẵn"), ("idea", "Từ ý tưởng, AI viết")])
        self.start.changed.connect(self._start)
        v.addWidget(self.start)
        self.stk = QStackedWidget()
        pw = QWidget()
        pv = QVBoxLayout(pw)
        pv.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        row.addWidget(button("Mở tệp Word, txt…", "", self.open_file))
        row.addStretch(1)
        self.count = label("", "Muted")
        row.addWidget(self.count)
        pv.addLayout(row)
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("Dán lời bình vào đây. Tiêu đề phần viết riêng một dòng, ví dụ:\n"
                                     "PHẦN I. KẾT QUẢ NỔI BẬT\nhoặc I. KẾT QUẢ NỔI BẬT")
        self.text.setMinimumHeight(260)
        self.text.textChanged.connect(lambda: self.count.setText(f"{len(self.text.toPlainText().split())} chữ"))
        pv.addWidget(self.text, 1)
        self.stk.addWidget(pw)
        iw = QWidget()
        iv = QVBoxLayout(iw)
        iv.setContentsMargins(0, 0, 0, 0)
        self.idea = QPlainTextEdit()
        self.idea.setPlaceholderText("Chủ đề, ý chính của video")
        self.idea.setFixedHeight(90)
        iv.addWidget(field("Ý tưởng", self.idea))
        self.notes = QPlainTextEdit()
        self.notes.setPlaceholderText("Số liệu, sự việc anh có (AI chỉ được dùng số liệu ở đây, không tự bịa)")
        self.notes.setMinimumHeight(140)
        iv.addWidget(field("Số liệu, tư liệu chữ", self.notes))
        self.minutes = QSpinBox()
        self.minutes.setRange(1, 20)
        self.minutes.setSuffix(" phút")
        iv.addWidget(field("Độ dài", self.minutes))
        iv.addStretch(1)
        self.stk.addWidget(iw)
        v.addWidget(self.stk, 1)
        self.result = label("", "Muted", True)
        v.addWidget(self.result)
        self.lay.addWidget(scroll_page(inner), 1)
        self._loading = False

    def reload(self):
        if not self.p or self.p.engine != "media":
            return
        d = self.p.data
        self._loading = True
        self.kind.setCurrentIndex(max(1, self.kind.findData(d.get("kind") or "tong_ket")))
        self.theme.setCurrentIndex(max(0, self.theme.findData(d.get("theme") or "do_vang")))
        kd = K.get(d.get("kind") or "tong_ket")
        self.subs.setChecked(bool(d.get("subtitles", kd.get("subtitles"))))
        self.heads.setChecked(bool(d.get("read_headings", True)))
        self.start.set_value(d.get("start") or "paste")
        self.text.setPlainText(d.get("narration") or "")
        self.idea.setPlainText(d.get("topic") or "")
        self.notes.setPlainText((d.get("inputs") or {}).get("notes", ""))
        self.minutes.setValue(int(d.get("minutes", 3)))
        self._loading = False
        self._start()
        self._kind_desc()
        self._theme_pic()
        self._summary()

    def on_data(self, part):
        if part in ("script", "narration"):
            self.reload()

    def _set(self, key, val):
        if self._loading or not self.p:
            return
        self.p.data[key] = val
        self.p.save()

    def _kind(self, *_):
        if self._loading:
            return
        k = self.kind.currentData() or "tong_ket"
        self._set("kind", k)
        kd = K.get(k)
        self._loading = True
        self.subs.setChecked(bool(kd.get("subtitles")))
        self.theme.setCurrentIndex(max(0, self.theme.findData(kd.get("theme", "do_vang"))))
        self._loading = False
        self._set("subtitles", bool(kd.get("subtitles")))
        self._set("theme", self.theme.currentData())
        self._set("music_mood", kd.get("music", "trang_trong"))
        self._kind_desc()
        self._theme_pic()

    def _kind_desc(self):
        kd = K.get(self.kind.currentData() or "tong_ket")
        t = kd.get("desc", "")
        if kd.get("sensitive_warn"):
            t += "  Loại này dễ chạm chuyện nhạy cảm: tool nhắc khi gặp từ cần kiểm lại."
        self.kind_desc.setText(t)

    def _theme(self, *_):
        if self._loading:
            return
        self._set("theme", self.theme.currentData())
        self._theme_pic()

    def _theme_pic(self):
        from ..media_preview import theme_frames, to_pixmap
        import numpy as np
        try:
            f = theme_frames(self.theme.currentData() or "do_vang")
            self.theme_pic.setPixmap(to_pixmap(np.hstack(f)).scaledToHeight(120, Qt.SmoothTransformation))
        except Exception as e:  # noqa: BLE001
            self.theme_pic.setText("Không xem trước được mẫu: " + str(e)[:100])

    def save_kind(self):
        d = KindDialog(self, self.kind.currentData() or "tong_ket", self.theme.currentData() or "do_vang",
                       self.subs.isChecked())
        if d.exec() == QDialog.Accepted and d.key:
            self.kind.blockSignals(True)
            self.kind.clear()
            nk = kind_combo(d.key)
            for i in range(nk.count()):
                self.kind.addItem(nk.itemText(i), nk.itemData(i))
                if nk.itemData(i) is None:
                    self.kind.model().item(i).setEnabled(False)
            self.kind.setCurrentIndex(max(1, self.kind.findData(d.key)))
            self.kind.blockSignals(False)
            self._set("kind", d.key)
            self._kind_desc()

    def save_theme(self):
        d = ThemeDialog(self, self.theme.currentData() or "do_vang")
        if d.exec() == QDialog.Accepted and d.key:
            from ..media_preview import theme_frames
            theme_frames.cache_clear()
            self.theme.blockSignals(True)
            self.theme.clear()
            nt = theme_combo(d.key)
            for i in range(nt.count()):
                self.theme.addItem(nt.itemText(i), nt.itemData(i))
            self.theme.setCurrentIndex(max(0, self.theme.findData(d.key)))
            self.theme.blockSignals(False)
            self._set("theme", d.key)
            self._theme_pic()

    def _start(self, *_):
        idea = self.start.value() == "idea"
        self.stk.setCurrentIndex(1 if idea else 0)
        self.go_btn.setText("AI viết lời bình" if idea else "Tách lời bình")
        self._set("start", "idea" if idea else "paste")

    def open_file(self):
        f, _ = QFileDialog.getOpenFileName(self, "Mở lời bình", "", TEXT_FILTER)
        if not f:
            return
        try:
            t = read_docx(f) if f.lower().endswith(".docx") else open(f, encoding="utf-8-sig", errors="replace").read()
        except Exception as e:  # noqa: BLE001
            info(self, "Không đọc được tệp", str(e))
            return
        self.text.setPlainText(t)

    def split_now(self):
        if not self.p:
            return
        use_ai = self.use_ai.isChecked()
        if self.start.value() == "idea":
            d = self.p.data
            d["topic"] = self.idea.toPlainText().strip()
            d["minutes"] = self.minutes.value()
            notes = self.notes.toPlainText().strip()
            d.setdefault("inputs", {})["notes"] = notes
            d["sources"] = [{"id": "S1", "title": "Số liệu anh đưa", "text": notes, "used": True}] if notes else []
            if not d["topic"]:
                info(self, "Chưa có ý tưởng", "Anh ghi chủ đề, ý chính của video trước.")
                return
            self.p.save()
            self.run("narration", lambda st: st.write_narration(), "AI viết lời bình")
            return
        text = self.text.toPlainText()
        if not text.strip():
            info(self, "Chưa có lời bình", "Anh dán lời bình hoặc mở tệp Word.")
            return
        if self.p.scenes and self.p.data.get("narration") and self.p.data["narration"] != text and \
                not ask(self, "Tách lại lời bình", "Lời bình đã đổi. Tách lại? Cảnh nào còn y nguyên câu thì giữ ảnh "
                                                   "và bìa đã chọn."):
            return
        self.run("narration", lambda st: st.set_narration(text, use_ai), "Tách lời bình")

    def _summary(self):
        if not self.p or not self.p.scenes:
            self.result.setText("")
            return
        from ...story import narration as N
        sc = self.p.scenes
        nsent = sum(len(s.get("say") or []) for s in sc)
        parts = len({s.get("part") for s in sc})
        nums = sum(len(b.get("items") or b.get("rows") or []) for s in sc for b in s.get("blocks") or [])
        bad = N.check_numbers(sc, self.p.data.get("sources"))
        how = (self.p.data.get("script") or {}).get("how", "")
        t = (f"Đã tách: {parts} phần, {nsent} câu, {len(sc)} cảnh ({how}), {nums} mục số liệu, danh sách hiện lên "
             f"màn hình.")
        if bad:
            t += f"  {len(bad)} số chưa tìm thấy trong câu nguồn, anh xem ở bước Cảnh và bìa."
        if self.start.value() == "idea" and self.p.data.get("narration"):
            self.text.setPlainText(self.p.data["narration"])
        self.result.setText(t)


class KindDialog(QDialog):
    """Loại nội dung riêng của anh: dựa trên một loại có sẵn, đổi tên, quy tắc viết, mẫu, phụ đề."""

    def __init__(self, parent, base: str, theme: str, subs: bool):
        super().__init__(parent)
        self.setWindowTitle("Loại nội dung của tôi")
        self.setMinimumWidth(520)
        self.key = ""
        b = K.get(base)
        v = QVBoxLayout(self)
        self.name = QLineEdit(("Bản của tôi: " + b["label"]) if not b.get("custom") else b["label"])
        v.addWidget(field("Tên loại", self.name))
        self.desc = QPlainTextEdit(b.get("desc", ""))
        self.desc.setFixedHeight(60)
        v.addWidget(field("Mô tả ngắn", self.desc))
        self.rules = QPlainTextEdit(b.get("rules", ""))
        self.rules.setFixedHeight(90)
        v.addWidget(field("Quy tắc cho AI khi viết, chia cảnh", self.rules))
        self.parts = QLineEdit(", ".join(b.get("parts") or []))
        v.addWidget(field("Các phần gợi ý (cách nhau bằng dấu phẩy)", self.parts))
        self.th = theme_combo(theme)
        v.addWidget(field("Mẫu giao diện mặc định", self.th))
        self.subs = QCheckBox("Có phụ đề")
        self.subs.setChecked(subs)
        v.addWidget(self.subs)
        self.base = base
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Lưu loại")
        bb.button(QDialogButtonBox.Cancel).setText("Huỷ")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _ok(self):
        import unicodedata
        name = self.name.text().strip()
        if not name:
            return
        slug = unicodedata.normalize("NFD", name.replace("đ", "d").replace("Đ", "D"))
        slug = "rieng_" + "".join(c for c in slug if unicodedata.category(c) != "Mn")
        data = dict(K.get(self.base), label=name, desc=self.desc.toPlainText().strip(),
                    rules=self.rules.toPlainText().strip(),
                    parts=[x.strip() for x in self.parts.text().split(",") if x.strip()],
                    theme=self.th.currentData() or "do_vang", subtitles=self.subs.isChecked())
        data.pop("custom", None)
        self.key = K.save_custom(slug, data)
        self.accept()


class ThemeDialog(QDialog):
    """Mẫu giao diện riêng: chép từ một mẫu có sẵn, đổi màu nhấn, màu nền, kiểu chữ tiêu đề; xem trước ngay."""

    def __init__(self, parent, base: str):
        super().__init__(parent)
        from ...render.media import themes as T
        self.setWindowTitle("Mẫu giao diện của tôi")
        self.setMinimumWidth(620)
        self.key = ""
        self.base_key = base
        bt = T.get(base)
        self.base_name = bt.get("base") or base if bt.get("custom") else base
        v = QVBoxLayout(self)
        self.name = QLineEdit("Mẫu của tôi: " + bt.get("label", base))
        v.addWidget(field("Tên mẫu", self.name))
        row = QHBoxLayout()
        self.accent = bt.get("accent", "#ffd45a")
        bg = bt.get("bg") or {}
        self.c1, self.c2 = bg.get("c1", "#222222"), bg.get("c2", "#000000")
        self.b_acc = button("Màu nhấn", "", lambda: self._pick("accent"))
        self.b_c1 = button("Màu nền giữa", "", lambda: self._pick("c1"))
        self.b_c2 = button("Màu nền viền", "", lambda: self._pick("c2"))
        for b in (self.b_acc, self.b_c1, self.b_c2):
            row.addWidget(b)
        v.addLayout(row)
        self.fam = QComboBox()
        for k, t in (("montserrat", "Montserrat (đậm, hiện đại)"), ("lora", "Lora (có chân, trang trọng)"),
                     ("inter", "Inter (gọn)"), ("hand", "Chữ tay")):
            self.fam.addItem(t, k)
        self.fam.setCurrentIndex(max(0, self.fam.findData((bt.get("font") or {}).get("head", "montserrat"))))
        self.fam.activated.connect(lambda _: self._preview())
        v.addWidget(field("Kiểu chữ tiêu đề, con số", self.fam))
        self.pic = QLabel()
        self.pic.setFixedHeight(140)
        v.addWidget(self.pic)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Lưu mẫu")
        bb.button(QDialogButtonBox.Cancel).setText("Huỷ")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._sync()
        self._preview()

    def _sync(self):
        for b, c in ((self.b_acc, self.accent), (self.b_c1, self.c1), (self.b_c2, self.c2)):
            b.setStyleSheet(f"background:{c}; color:#000;")

    def _pick(self, which):
        from PySide6.QtWidgets import QColorDialog
        cur = {"accent": self.accent, "c1": self.c1, "c2": self.c2}[which]
        c = QColorDialog.getColor(QColor(cur), self)
        if c.isValid():
            setattr(self, which, c.name())
            self._sync()
            self._preview()

    def changes(self) -> dict:
        from ...render.media import themes as T
        bt = T.get(self.base_key)
        bg = dict(bt.get("bg") or {}, c1=self.c1, c2=self.c2)
        font = dict(bt.get("font") or {}, head=self.fam.currentData())
        return {"accent": self.accent, "bg": bg, "font": font}

    def _preview(self):
        import numpy as np
        from ...render.media import themes as T
        from ...render.media.renderer import MediaRenderer
        from ..media_preview import sample_plan, to_pixmap
        try:
            plan = sample_plan(self.base_key)
            plan["theme_data"] = T.merge(T.get(self.base_key), self.changes())
            r = MediaRenderer(plan, "16x9", scale=0.2)
            self.pic.setPixmap(to_pixmap(np.hstack([r.frame(2.95), r.frame(6.6)])))
        except Exception as e:  # noqa: BLE001
            self.pic.setText("Không xem trước được: " + str(e)[:100])

    def _ok(self):
        import unicodedata
        from ...render.media import themes as T
        name = self.name.text().strip()
        if not name:
            return
        slug = unicodedata.normalize("NFD", name.replace("đ", "d").replace("Đ", "D"))
        slug = "rieng_" + "".join(c for c in slug if unicodedata.category(c) != "Mn")
        base = T.get(self.base_key).get("base") or self.base_key
        self.key = T.save_custom(slug, name, base, self.changes())
        self.accept()


# ====================================================================== 2. Cảnh và bìa
class ScenesPage(Page):
    def __init__(self, state):
        super().__init__(state, "Bước 2", "Cảnh và bìa",
                         "Mỗi cảnh: bố cục, chữ trên màn hình, khối số liệu và giọng đọc. Số trên màn hình phải có "
                         "trong câu nguồn. Bìa mở đầu, bìa từng phần và bìa kết sửa ở nút Sửa bìa.")
        self.actions.addWidget(button("Xem thử cảnh", "", self.preview))
        self.actions.addWidget(button("Lưu cảnh", "Primary", self.save))
        self.actions.addWidget(button("Sang Giọng đọc  →", "Gold", lambda: self.state.goto.emit("voice", {})))
        split = QSplitter(Qt.Horizontal)
        self.lay.addWidget(split, 1)
        self.list = QListWidget()
        self.list.setMinimumWidth(240)
        self.list.currentRowChanged.connect(self.show_scene)
        split.addWidget(self.list)
        ed = QWidget()
        v = QVBoxLayout(ed)
        v.setContentsMargins(8, 0, 8, 0)
        grid = FieldGrid(3, 200)
        from ...render.media.layouts import LAYOUTS
        self.layout_cb = QComboBox()
        for k, t in LAYOUTS.items():
            self.layout_cb.addItem(t, k)
        self.layout_cb.activated.connect(lambda _: self._layout_changed())
        grid.add(field("Bố cục", self.layout_cb))
        self.side = QComboBox()
        self.side.addItem("Khối bên phải", "phai")
        self.side.addItem("Khối bên trái", "trai")
        grid.add(field("Vị trí khối", self.side))
        self.voice = QComboBox()
        grid.add(field("Giọng đọc cảnh này", self.voice, "Để trống: dùng giọng chung ở bước Giọng đọc."))
        v.addWidget(grid)
        self.title = QLineEdit()
        self.title.setPlaceholderText("Dòng tiêu đề trên màn hình (để trống nếu không cần)")
        v.addWidget(field("Tiêu đề", self.title))
        self.caption = QLineEdit()
        self.caption.setPlaceholderText("Dải chữ dưới ảnh (bố cục Ảnh lớn)")
        v.addWidget(field("Dải chữ", self.caption))
        self.cover_row = QWidget()
        ch = QHBoxLayout(self.cover_row)
        ch.setContentsMargins(0, 0, 0, 0)
        self.cover_lbl = label("", "Muted", True)
        ch.addWidget(self.cover_lbl, 1)
        ch.addWidget(button("Sửa bìa…", "Gold", self.edit_cover))
        v.addWidget(self.cover_row)
        self.sents = label("", "Muted", True)
        self.sents.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(field("Câu đọc trong cảnh (giữ nguyên lời bình)", self.sents))
        brow = QHBoxLayout()
        from ...render.media import blocks as B
        self.btype = QComboBox()
        self.btype.addItem("Không có khối", "")
        for n in B.available():
            self.btype.addItem(B.label(n), n)
        self.btype.activated.connect(lambda _: self._btype_changed())
        brow.addWidget(field("Khối trên màn hình", self.btype), 1)
        self.btitle = QLineEdit()
        self.btitle.setPlaceholderText("Tên khối (không bắt buộc)")
        brow.addWidget(field("Tên khối", self.btitle), 1)
        v.addLayout(brow)
        self.cols = QLineEdit()
        self.cols.setPlaceholderText("Tên cột, cách nhau bằng dấu |")
        self.cols_box = field("Cột của bảng", self.cols)
        v.addWidget(self.cols_box)
        self.table = QTableWidget(0, 3)
        self.table.setMinimumHeight(170)
        self.table.horizontalHeader().setStretchLastSection(True)
        v.addWidget(self.table)
        tr = QHBoxLayout()
        tr.addWidget(button("＋ Dòng", "", self.add_row))
        tr.addWidget(button("Bỏ dòng", "Danger", self.del_row))
        tr.addStretch(1)
        v.addLayout(tr)
        self.warn = label("", "Warn", True)
        v.addWidget(self.warn)
        self.prev = QLabel()
        self.prev.setMinimumHeight(10)
        v.addWidget(self.prev)
        v.addStretch(1)
        split.addWidget(scroll_page(ed))
        split.setSizes([280, 800])
        self.cur = -1

    def reload(self):
        if not self.p or self.p.engine != "media":
            return
        from ..common import voice_options
        self.voice.clear()
        self.voice.addItem("Giọng chung", "")
        for k, t in voice_options():
            self.voice.addItem(t, k)
        self._fill_list()

    def on_data(self, part):
        if part in ("script", "media", "narration", "match"):
            self._fill_list()

    def _fill_list(self):
        row = max(0, self.list.currentRow())
        self.list.blockSignals(True)
        self.list.clear()
        from ...render.media.layouts import LAYOUTS
        for i, sc in enumerate(self.p.scenes):
            first = next((s.get("display", "") for s in sc.get("say") or []), "")
            name = sc.get("title") or ((sc.get("cover") or {}).get("lines") or [{}])[0].get("text", "") or first
            mark = "⚠ " if any(sh.get("flag") for sh in sc.get("shots") or []) else ""
            short = {"anh_lon": "Ảnh lớn", "anh_khoi": "Ảnh + khối", "ba_anh": "3 ảnh", "ba_anh_doc": "3 ảnh dọc",
                     "khoi": "Khối", "tran": "Tràn", "cuon": "Cuộn", "bia": "Bìa", "ket": "Kết"}
            lay = short.get(sc.get("layout"), LAYOUTS.get(sc.get("layout"), sc.get("layout") or "")[:10])
            self.list.addItem(f"{i + 1}. {mark}{lay}: {name[:60]}")
        self.list.blockSignals(False)
        if self.p.scenes:
            self.list.setCurrentRow(min(row, len(self.p.scenes) - 1))
            self.show_scene(self.list.currentRow())

    def focus_args(self, args):
        if "scene" in args and self.p and 0 <= args["scene"] < len(self.p.scenes):
            self.list.setCurrentRow(args["scene"])

    def show_scene(self, i):
        if not self.p or i < 0 or i >= len(self.p.scenes):
            return
        self.cur = i
        sc = self.p.scenes[i]
        self.layout_cb.setCurrentIndex(max(0, self.layout_cb.findData(sc.get("layout", "anh_lon"))))
        self.side.setCurrentIndex(max(0, self.side.findData(sc.get("side", "phai"))))
        self.voice.setCurrentIndex(max(0, self.voice.findData(sc.get("voice", ""))))
        self.title.setText(sc.get("title", ""))
        self.caption.setText(sc.get("caption", ""))
        self.sents.setText("\n".join(f"{k + 1}. {s.get('display', '')}" for k, s in enumerate(sc.get("say") or [])))
        b = (sc.get("blocks") or [{}])[0] if sc.get("blocks") else {}
        self.btype.setCurrentIndex(max(0, self.btype.findData(b.get("type", ""))))
        self.btitle.setText(b.get("title", ""))
        self.cols.setText(" | ".join(b.get("columns") or []))
        self._fill_table(b)
        self._layout_changed(save=False)
        self._check()
        self.prev.clear()

    def _schema(self, t):
        return SCHEMA.get(t, [("value", "Số"), ("label", "Nhãn")])

    def _fill_table(self, b):
        t = b.get("type", "")
        say_ids = [s.get("id") for s in (self.p.scenes[self.cur].get("say") or [])]
        if t == "bang":
            sch = [("cells", "Các ô (cách nhau bằng |)")]
            items = b.get("rows") or []
        else:
            sch = self._schema(t)
            items = b.get("items") or []
        heads = [h for _, h in sch] + ["Câu nguồn"]
        self.table.clear()
        self.table.setColumnCount(len(heads))
        self.table.setHorizontalHeaderLabels(heads)
        self.table.setRowCount(len(items))
        for r, it in enumerate(items):
            for c, (key, _) in enumerate(sch):
                val = " | ".join(it.get("cells") or []) if key == "cells" else it.get(key, "")
                self.table.setItem(r, c, QTableWidgetItem(str(val)))
            fr = it.get("from")
            k = say_ids.index(fr) + 1 if fr in say_ids else ""
            self.table.setItem(r, len(heads) - 1, QTableWidgetItem(str(k) if k else (str(fr) if fr else "")))
        self.table.resizeColumnsToContents()
        self.cols_box.setVisible(t == "bang")
        fixed = t in ("phong_to", "san_dau")
        self.table.setEnabled(not fixed)
        self.table.setToolTip("Khối này giữ theo gợi ý, chưa sửa trong bảng được" if fixed else "")

    def _btype_changed(self):
        self._fill_table({"type": self.btype.currentData() or ""})

    def _layout_changed(self, save=True):
        lay = self.layout_cb.currentData()
        cover = lay in ("bia", "ket")
        self.cover_row.setVisible(cover)
        sc = self.p.scenes[self.cur] if self.p and 0 <= self.cur < len(self.p.scenes) else {}
        cv = sc.get("cover") or {}
        m = {"mau": "mẫu có sẵn", "nen": "ảnh nền của anh", "boc": "bìa hoàn chỉnh đã bóc lớp"}.get(cv.get("mode"), "mẫu có sẵn")
        extra = ""
        if cv.get("mode") == "boc" and not cv.get("ok"):
            extra = " (chưa bóc sạch, dùng bìa gốc với hiệu ứng nhẹ)"
        self.cover_lbl.setText(f"Bìa làm theo cách: {m}{extra}.")

    def add_row(self):
        self.table.insertRow(self.table.rowCount())

    def del_row(self):
        r = self.table.currentRow()
        if r >= 0:
            self.table.removeRow(r)

    def _cell(self, r, c):
        it = self.table.item(r, c)
        return it.text().strip() if it else ""

    def collect(self) -> dict:
        sc = copy.deepcopy(self.p.scenes[self.cur])
        sc["layout"] = self.layout_cb.currentData()
        sc["side"] = self.side.currentData()
        v = self.voice.currentData()
        if v:
            sc["voice"] = v
        else:
            sc.pop("voice", None)
        for k, w in (("title", self.title), ("caption", self.caption)):
            if w.text().strip():
                sc[k] = w.text().strip()
            else:
                sc.pop(k, None)
        t = self.btype.currentData() or ""
        say = sc.get("say") or []
        old = (sc.get("blocks") or [{}])[0] if sc.get("blocks") else {}
        olds = old.get("items") or old.get("rows") or []
        if not t:
            sc["blocks"] = (sc.get("blocks") or [])[1:]
        else:
            b = {"type": t}
            if self.btitle.text().strip():
                b["title"] = self.btitle.text().strip()
            n = self.table.columnCount()
            its = []
            sch = [("cells", "")] if t == "bang" else self._schema(t)
            for r in range(self.table.rowCount()):
                src = self._cell(r, n - 1)
                fr = None
                if src.isdigit() and 1 <= int(src) <= len(say):
                    fr = say[int(src) - 1]["id"]
                elif src:
                    fr = src
                o = olds[r] if r < len(olds) else {}
                it = {k: v for k, v in o.items() if k not in [x for x, _ in sch] + ["from", "at"]}
                for c, (key, _) in enumerate(sch):
                    val = self._cell(r, c)
                    if key == "cells":
                        it["cells"] = [x.strip() for x in val.split("|")]
                    elif val:
                        it[key] = val
                if not any(str(it.get(k, "")).strip() for k, _ in sch if k != "cells") and t != "bang":
                    continue
                if fr:
                    it["from"] = fr
                    it["at"] = o.get("at") if o.get("from") == fr and o.get("at") else [fr, round(0.15 + 0.15 * (r % 4), 2)]
                its.append(it)
            if t == "bang":
                b["columns"] = [x.strip() for x in self.cols.text().split("|") if x.strip()]
                b["rows"] = its
            else:
                b["items"] = its
            sc["blocks"] = [b] + (sc.get("blocks") or [])[1:]
        return sc

    def _check(self):
        from ...story import narration as N
        bad = [x for x in N.check_numbers([self.p.scenes[self.cur]], self.p.data.get("sources"))]
        self.warn.setText(("Số chưa tìm thấy trong câu nguồn (bản đẹp sẽ chưa dựng được tới khi sửa): " +
                           "; ".join(f"{x.get('value')}" for x in bad[:6])) if bad else "")

    def save(self):
        if not self.p or self.cur < 0:
            return
        self.p.snapshot()
        self.p.scenes[self.cur] = self.collect()
        self.state.touch("script")
        self._check()

    def edit_cover(self):
        if self.cur < 0:
            return
        self.save()
        from ..cover_editor import CoverDialog
        d = CoverDialog(self, self.state, self.cur)
        if d.exec() == QDialog.Accepted:
            self.p.snapshot()
            self.p.scenes[self.cur]["cover"] = d.cv
            self.state.touch("script")
            self._layout_changed(False)

    def preview(self):
        if self.cur < 0:
            return
        from ..common import Bg
        from ..media_preview import scene_frames, to_pixmap
        import numpy as np
        sc = self.collect()
        p = self.p
        self.prev.setText("Đang dựng thử…")
        t = Bg(lambda: scene_frames(p, sc, None, 4, 300), self)
        t.done.connect(lambda fr: self.prev.setPixmap(to_pixmap(np.hstack(fr))))
        t.error.connect(lambda m: self.prev.setText("Không dựng thử được: " + m[:200]))
        self._job = t.start()


# ====================================================================== 4. Ảnh và video
PRIVACY = ("Để AI chọn ảnh hợp với từng câu, tool gửi ảnh thu nhỏ (cạnh dài 512 điểm ảnh) và khung hình đại diện của "
           "video lên dịch vụ AI anh chọn trong Cài đặt (khoá Gemini của Google hoặc AI Gateway của anh). Ảnh gốc "
           "không gửi đi. Mô tả AI trả về được lưu trên máy để lần sau không phải gửi lại.\n\n"
           "Nếu ảnh có người cần giữ kín, anh chọn Ghép tay: tool ghép theo tên thư mục và thứ tự, không gửi ảnh nào.")


class MediaPage(Page):
    def __init__(self, state):
        super().__init__(state, "Bước 4", "Ảnh và video",
                         "Thêm ảnh, video thật của anh. Tool lọc ảnh trùng, ảnh mờ, tối, cắt video thành từng cảnh "
                         "quay. AI xem ảnh rồi ghép vào câu phù hợp; anh duyệt và đổi ở thẻ Duyệt ghép.")
        self.actions.addWidget(button("＋ Ảnh, video", "", self.add_files))
        self.actions.addWidget(button("＋ Thư mục", "", self.add_folder))
        self.actions.addWidget(button("Ghép vào cảnh", "Primary", self.match))
        self.actions.addWidget(button("Sang Timeline  →", "Gold", lambda: self.state.goto.emit("timeline", {})))
        self.tabs = QTabWidget()
        self.lay.addWidget(self.tabs, 1)
        self.grid = QListWidget()
        self.grid.setViewMode(QListWidget.IconMode)
        self.grid.setIconSize(QSize(168, 112))
        self.grid.setGridSize(QSize(186, 150))
        self.grid.setResizeMode(QListWidget.Adjust)
        self.grid.setMovement(QListWidget.Static)
        self.grid.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.grid.setContextMenuPolicy(Qt.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(self._grid_menu)
        self.tabs.addTab(self.grid, "Tư liệu")
        self.review_inner = QWidget()
        self.review = QVBoxLayout(self.review_inner)
        self.review.setSpacing(6)
        self.tabs.addTab(scroll_page(self.review_inner), "Duyệt ghép")
        row = QHBoxLayout()
        self.reuse = QCheckBox("Cho dùng lại một ảnh ở nhiều cảnh")
        self.reuse.toggled.connect(self._reuse)
        row.addWidget(self.reuse)
        row.addStretch(1)
        self.stat = label("", "Muted")
        row.addWidget(self.stat)
        self.lay.addLayout(row)

    def reload(self):
        if not self.p or self.p.engine != "media":
            return
        self.reuse.blockSignals(True)
        self.reuse.setChecked(bool(self.p.data.get("allow_reuse")))
        self.reuse.blockSignals(False)
        self._fill_grid()
        self._fill_review()

    def on_data(self, part):
        if part in ("media", "images", "script", "voice", "match", "add_media"):
            self.reload()

    def _reuse(self, b):
        self.p.data["allow_reuse"] = bool(b)
        self.p.save()

    def _items(self):
        med = self.p.data.get("media") or {}
        items = med.get("items") or {}
        return [items[i] for i in med.get("order") or [] if i in items]

    def _fill_grid(self):
        self.grid.clear()
        n_dup = n_off = n_vid = 0
        for it in self._items():
            tags = []
            if it["type"] == "video":
                tags.append(f"video {it.get('dur', 0):.0f}s")
                n_vid += 1
            if it.get("dup_of"):
                tags.append("trùng")
                n_dup += 1
            if it.get("off"):
                tags.append("đã bỏ")
                n_off += 1
            if it["type"] == "image" and float(it.get("sharp", 999)) < 40:
                tags.append("mờ")
            if float(it.get("bright", 128)) < 45:
                tags.append("tối")
            if it.get("desc"):
                tags.append("AI đã xem")
            pm = QPixmap(it.get("thumb", ""))
            if pm.isNull():
                pm = QPixmap(168, 112)
                pm.fill(QColor("#222"))
            text = (it.get("name") or "")[:22] + ("\n" + ", ".join(tags) if tags else "")
            li = QListWidgetItem(QIcon(pm), text)
            li.setData(Qt.UserRole, it["id"])
            if it.get("dup_of") or it.get("off"):
                li.setForeground(QColor("#888"))
            self.grid.addItem(li)
        n = len(self._items())
        self.stat.setText(f"{n} tư liệu, {n_vid} cảnh quay video, {n_dup} ảnh trùng, {n_off} đã bỏ" if n else
                          "Chưa có tư liệu")

    def _grid_menu(self, pos):
        ids = [i.data(Qt.UserRole) for i in self.grid.selectedItems()]
        if not ids:
            return
        items = (self.p.data.get("media") or {}).get("items") or {}
        m = QMenu(self)
        m.addAction("Bỏ, không dùng", lambda: self._set_off(ids, True))
        m.addAction("Dùng lại", lambda: self._set_off(ids, False))
        if len(ids) == 1 and items.get(ids[0], {}).get("desc"):
            d = items[ids[0]]["desc"]
            m.addAction("AI thấy: " + str(d.get("text") if isinstance(d, dict) else d)[:80]).setEnabled(False)
        m.exec(self.grid.mapToGlobal(pos))

    def _set_off(self, ids, off):
        items = self.p.data["media"]["items"]
        for i in ids:
            if i in items:
                items[i]["off"] = off
                if not off:
                    items[i].pop("dup_of", None)
        self.state.touch("media")

    def add_files(self):
        from ...story.media_assets import IMG_EXT, VID_EXT
        ext = " ".join("*" + e for e in sorted(IMG_EXT | VID_EXT))
        fs, _ = QFileDialog.getOpenFileNames(self, "Chọn ảnh, video", "", f"Ảnh, video ({ext})")
        if fs:
            self.run("add_media", lambda st: st.add_media(fs), "Thêm tư liệu")

    def add_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục ảnh, video (tên thư mục con giúp ghép đúng)")
        if d:
            self.run("add_media", lambda st: st.add_media([d]), "Thêm tư liệu")

    def _privacy(self) -> str:
        """Trả 'ai' (đồng ý gửi ảnh thu nhỏ), 'tay' (ghép tay), '' (huỷ)."""
        cfg = self.state.cfg
        if (cfg.get("media") or {}).get("privacy_ok"):
            return "ai"
        mb = QMessageBox(self)
        mb.setWindowTitle("Gửi ảnh thu nhỏ cho AI")
        mb.setText(PRIVACY)
        yes = mb.addButton("Đồng ý gửi", QMessageBox.AcceptRole)
        hand = mb.addButton("Ghép tay, không gửi ảnh", QMessageBox.RejectRole)
        mb.addButton("Huỷ", QMessageBox.DestructiveRole)
        mb.exec()
        if mb.clickedButton() is yes:
            cfg.setdefault("media", {})["privacy_ok"] = True
            self.state.save_cfg()
            return "ai"
        if mb.clickedButton() is hand:
            return "tay"
        return ""

    def match(self):
        if not self.p.scenes:
            info(self, "Chưa có lời bình", "Anh tách lời bình ở bước 1 trước.")
            return
        if not self._items():
            info(self, "Chưa có tư liệu", "Anh thêm ảnh, video trước.")
            return
        how = self._privacy()
        if not how:
            return
        if how == "ai":
            self.p.data.setdefault("media", {})["ai_ok"] = True
        use_ai = how == "ai"
        self.run("match", lambda st: st.match_media(use_ai), "Ghép tư liệu vào cảnh")

    # ------------------------------------------------------------ duyệt ghép
    def _fill_review(self):
        while self.review.count():
            it = self.review.takeAt(0)
            if it.widget():
                it.widget().setParent(None)
        items = (self.p.data.get("media") or {}).get("items") or {}
        flagged = 0
        for i, sc in enumerate(self.p.scenes):
            if sc.get("layout") in ("bia", "ket") and not sc.get("shots"):
                continue
            fr = QFrame()
            fr.setObjectName("Card")
            h = QHBoxLayout(fr)
            h.setContentsMargins(8, 6, 8, 6)
            say = sc.get("say") or []
            txt = label(f"Cảnh {i + 1}. " + (sc.get("title") or (say[0].get("display", "") if say else ""))[:110],
                        "", True)
            txt.setFixedWidth(220)
            h.addWidget(txt)
            box = QWidget()
            fl = FlowLayout(box, 6)
            h.addWidget(box, 1)
            for k, sh in enumerate(sc.get("shots") or []):
                it = items.get(str(sh.get("src"))) or {}
                b = QToolButton()
                pm = QPixmap(it.get("thumb", ""))
                if pm.isNull():
                    pm = QPixmap(120, 80)
                    pm.fill(QColor("#222"))
                b.setIcon(QIcon(pm.scaled(108, 72, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)))
                b.setIconSize(QSize(108, 72))
                sc_ = float(sh.get("score", 0.6))
                col = "#d9534f" if sh.get("flag") else ("#36c26b" if sc_ >= 0.7 else "#e0a030")
                if sh.get("flag"):
                    flagged += 1
                b.setStyleSheet(f"QToolButton {{ border: 3px solid {col}; border-radius: 4px; }}")
                tip = (sh.get("why") or "") + (("\n⚠ " + sh["flag"]) if sh.get("flag") else "")
                b.setToolTip(tip.strip() or it.get("name", ""))
                b.clicked.connect(lambda _=False, i=i, k=k, b=b: self._shot_menu(i, k, b))
                fl.addWidget(b)
            add = QToolButton()
            add.setText("＋")
            add.setToolTip("Thêm ảnh, video cho cảnh này")
            add.setFixedSize(40, 80)
            add.clicked.connect(lambda _=False, i=i: self._pick(i, None))
            fl.addWidget(add)
            self.review.addWidget(fr)
        self.review.addStretch(1)
        if self.p.scenes and any(sc.get("shots") for sc in self.p.scenes):
            self.tabs.setTabText(1, f"Duyệt ghép ({flagged} chỗ cần xem)" if flagged else "Duyệt ghép")

    def _shot_menu(self, i, k, btn):
        sc = self.p.scenes[i]
        items = (self.p.data.get("media") or {}).get("items") or {}
        m = QMenu(self)
        alts = [a for a in sc.get("alts") or [] if a in items][:5]
        if alts:
            sub = m.addMenu("Đổi sang ảnh gợi ý")
            for a in alts:
                act = sub.addAction(QIcon(QPixmap(items[a].get("thumb", ""))), items[a].get("name", a)[:40])
                act.triggered.connect(lambda _=False, a=a: self._replace(i, k, a))
        m.addAction("Chọn trong kho…", lambda: self._pick(i, k))
        m.addAction("Đánh dấu đã duyệt", lambda: self._ok(i, k))
        m.addAction("Bỏ ảnh này khỏi cảnh", lambda: self._remove(i, k))
        m.exec(btn.mapToGlobal(btn.rect().bottomLeft()))

    def _replace(self, i, k, src):
        items = self.p.data["media"]["items"]
        sc = self.p.scenes[i]
        self.p.snapshot()
        old = sc["shots"][k]
        it = items[src]
        new = dict(old, src=src, type=it["type"], why="Anh chọn", score=1.0)
        new.pop("flag", None)
        if it["type"] == "video":
            new["in"], new["mute"] = float(it.get("in", 0)), True
        else:
            new.pop("in", None)
        sc["shots"][k] = new
        sc["alts"] = [a for a in sc.get("alts") or [] if a != src] + [old.get("src")]
        self.state.touch("media")

    def _ok(self, i, k):
        sh = self.p.scenes[i]["shots"][k]
        sh.pop("flag", None)
        sh["score"] = max(0.7, float(sh.get("score", 0.6)))
        self.state.touch("media")

    def _remove(self, i, k):
        self.p.snapshot()
        sh = self.p.scenes[i]["shots"].pop(k)
        self.p.scenes[i].setdefault("alts", []).insert(0, sh.get("src"))
        self.state.touch("media")

    def _pick(self, i, k):
        d = PickDialog(self, [it for it in self._items() if not it.get("off")])
        if d.exec() != QDialog.Accepted or not d.chosen:
            return
        if k is None:
            sc = self.p.scenes[i]
            say = sc.get("say") or []
            it = self.p.data["media"]["items"][d.chosen]
            self.p.snapshot()
            sh = {"src": d.chosen, "type": it["type"], "at": [say[-1]["id"], 0.5] if say else None, "why": "Anh chọn",
                  "score": 1.0, "move": "vao"}
            if it["type"] == "video":
                sh["in"], sh["mute"] = float(it.get("in", 0)), True
            sc.setdefault("shots", []).append(sh)
            self.state.touch("media")
        else:
            self._replace(i, k, d.chosen)


class PickDialog(QDialog):
    def __init__(self, parent, items):
        super().__init__(parent)
        self.setWindowTitle("Chọn tư liệu")
        self.resize(900, 600)
        self.chosen = None
        v = QVBoxLayout(self)
        self.g = QListWidget()
        self.g.setViewMode(QListWidget.IconMode)
        self.g.setIconSize(QSize(168, 112))
        self.g.setGridSize(QSize(186, 140))
        self.g.setResizeMode(QListWidget.Adjust)
        for it in items:
            li = QListWidgetItem(QIcon(QPixmap(it.get("thumb", ""))), (it.get("name") or "")[:24])
            li.setData(Qt.UserRole, it["id"])
            self.g.addItem(li)
        self.g.itemDoubleClicked.connect(lambda _: self._ok())
        v.addWidget(self.g)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Chọn")
        bb.button(QDialogButtonBox.Cancel).setText("Huỷ")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _ok(self):
        it = self.g.currentItem()
        if it:
            self.chosen = it.data(Qt.UserRole)
            self.accept()


_ = (FlowLayout, QScrollArea, QLineEdit)
