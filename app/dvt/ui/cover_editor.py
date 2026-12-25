"""Sửa bìa của Video thuyết minh (bìa mở đầu, bìa từng phần, bìa kết). Ba cách, chọn cho từng bìa:
1. Mẫu có sẵn: gõ chữ, chọn logo.
2. Ảnh nền của anh: thêm chữ, logo lên, kéo vị trí, chọn cỡ, màu, kiểu chữ.
3. Bìa hoàn chỉnh: tool bóc lớp chữ, logo, trang trí ra khỏi nền rồi cho chúng chuyển động."""
from __future__ import annotations

import copy
import os
import shutil
import time

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QFontDatabase, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QColorDialog, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFileDialog, QGraphicsPixmapItem, QGraphicsRectItem, QGraphicsScene,
                               QGraphicsSimpleTextItem, QGraphicsView, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QPlainTextEdit, QPushButton, QStackedWidget, QTabWidget, QVBoxLayout,
                               QWidget, QGraphicsItem)

from .. import paths
from .base import button, info, label
from .common import Bg
from .widgets import ChipGroup, field

CW, CH = 640, 360            # cỡ khung xem trên màn hình (16:9)
FAMS = [("montserrat", "Montserrat (đậm, hiện đại)"), ("lora", "Lora (có chân, trang trọng)"),
        ("hand", "Chữ tay"), ("inter", "Inter (gọn)")]
IMG_FILTER = "Ảnh (*.png *.jpg *.jpeg *.webp *.bmp)"


def _qfont(family: str, px: int) -> QFont:
    from ..render.media import draw as D
    path = D.font_path(family or "montserrat", "ExtraBold")
    fam = None
    if path and os.path.exists(path):
        fid = QFontDatabase.addApplicationFont(path)
        fams = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
        fam = fams[0] if fams else None
    f = QFont(fam or "Arial")
    f.setPixelSize(max(6, px))
    f.setBold(True)
    return f


def _cover_pix(path: str) -> QPixmap:
    pm = QPixmap(path)
    if pm.isNull():
        pm = QPixmap(CW, CH)
        pm.fill(QColor("#202226"))
        return pm
    pm = pm.scaled(CW, CH, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    return pm.copy((pm.width() - CW) // 2, (pm.height() - CH) // 2, CW, CH)


def _copy_in(project, path: str, sub: str = "covers") -> str:
    """Chép ảnh anh chọn vào thư mục dự án, để dự án mang đi máy khác vẫn đủ."""
    d = os.path.join(project.folder, sub)
    os.makedirs(d, exist_ok=True)
    dst = os.path.join(d, time.strftime("%H%M%S_") + os.path.basename(path))
    if os.path.abspath(path) != os.path.abspath(dst):
        shutil.copy2(path, dst)
    return dst


class Canvas(QGraphicsView):
    def __init__(self):
        self.sc = QGraphicsScene(0, 0, CW, CH)
        super().__init__(self.sc)
        self.setFixedSize(CW + 4, CH + 4)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setStyleSheet("background:#000; border:1px solid #33363d;")
        self.bg = QGraphicsPixmapItem()
        self.sc.addItem(self.bg)

    def set_bg(self, path: str):
        self.bg.setPixmap(_cover_pix(path) if path else QPixmap())


class TextItem(QGraphicsSimpleTextItem):
    def __init__(self, spec: dict, on_move):
        super().__init__(spec.get("text", ""))
        self.spec, self.on_move = spec, on_move
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemIsSelectable |
                      QGraphicsItem.ItemSendsGeometryChanges)
        self.refresh()

    def refresh(self):
        s = self.spec
        self.setText(s.get("text", ""))
        self.setFont(_qfont(s.get("family") or "montserrat", int(CH * float(s.get("size", 0.07)))))
        self.setBrush(QBrush(QColor(s.get("color") or "#ffffff")))
        self.setPen(QPen(QColor(0, 0, 0, 160), 0.8))
        r = self.boundingRect()
        self.setPos(float(s.get("x", 0.5)) * CW - r.width() / 2, float(s.get("y", 0.5)) * CH - r.height() / 2)

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionHasChanged:
            r = self.boundingRect()
            p = self.pos()
            self.spec["x"] = round((p.x() + r.width() / 2) / CW, 4)
            self.spec["y"] = round((p.y() + r.height() / 2) / CH, 4)
            self.on_move()
        return super().itemChange(change, value)


class LogoItem(QGraphicsPixmapItem):
    def __init__(self, path: str, box: dict, on_move):
        super().__init__()
        self.path, self.box, self.on_move = path, box, on_move
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemIsSelectable |
                      QGraphicsItem.ItemSendsGeometryChanges)
        self.refresh()

    def refresh(self):
        pm = QPixmap(self.path)
        if pm.isNull():
            return
        pm = pm.scaledToHeight(max(8, int(CH * float(self.box.get("h", 0.16)))), Qt.SmoothTransformation)
        self.setPixmap(pm)
        self.setPos(float(self.box.get("x", 0.5)) * CW - pm.width() / 2, float(self.box.get("y", 0.15)) * CH - pm.height() / 2)

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionHasChanged:
            pm = self.pixmap()
            p = self.pos()
            self.box["x"] = round((p.x() + pm.width() / 2) / CW, 4)
            self.box["y"] = round((p.y() + pm.height() / 2) / CH, 4)
            self.on_move()
        return super().itemChange(change, value)


class RegionItem(QGraphicsRectItem):
    COLORS = {"text": "#36c26b", "logo": "#3d8bff", "deco": "#e0a030"}

    def __init__(self, reg: dict, scale: float):
        x, y, w, h = reg["box"]
        super().__init__(0, 0, w * scale, h * scale)
        self.reg, self.k = reg, scale
        self.setPos(x * scale, y * scale)
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemIsSelectable |
                      QGraphicsItem.ItemSendsGeometryChanges)
        self.refresh()

    def refresh(self):
        c = QColor(self.COLORS.get(self.reg.get("kind"), "#ffffff"))
        self.setPen(QPen(c, 2))
        c.setAlpha(40)
        self.setBrush(QBrush(c))

    def sync(self):
        p, r = self.pos(), self.rect()
        self.reg["box"] = [int(round(p.x() / self.k)), int(round(p.y() / self.k)), int(round(r.width() / self.k)),
                           int(round(r.height() / self.k))]


class CoverDialog(QDialog):
    """Sửa một bìa. result() trả mô tả bìa (lưu vào cảnh)."""

    def __init__(self, parent, state, sc_index: int):
        super().__init__(parent)
        self.state, self.p = state, state.project
        self.idx = sc_index
        self.sc = self.p.scenes[sc_index]
        self.cv = copy.deepcopy(self.sc.get("cover") or {"mode": "mau"})
        self.setWindowTitle("Sửa bìa")
        self.setMinimumSize(1000, 660)
        v = QVBoxLayout(self)
        kind = "Bìa kết" if self.sc.get("layout") == "ket" else (
            "Bìa mở đầu" if sc_index == 0 else "Bìa đầu phần")
        v.addWidget(label(kind.upper(), "Kicker"))
        self.method = ChipGroup([("mau", "1. Mẫu có sẵn"), ("nen", "2. Ảnh nền của anh"),
                                 ("boc", "3. Bìa hoàn chỉnh, tự bóc lớp")])
        self.method.set_value(self.cv.get("mode", "mau"))
        v.addWidget(self.method)
        self.pages = QStackedWidget()
        v.addWidget(self.pages, 1)
        self.pages.addWidget(self._page_mau())
        self.pages.addWidget(self._page_nen())
        self.pages.addWidget(self._page_boc())
        self.method.changed.connect(self._method)
        row = QHBoxLayout()
        self.prev_btn = button("▶ Xem chuyển động", "", self.preview, "Dựng thử vài khung hình của bìa này")
        row.addWidget(self.prev_btn)
        self.prev = QLabel()
        self.prev.setFixedHeight(96)
        row.addWidget(self.prev, 1)
        v.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Dùng bìa này")
        bb.button(QDialogButtonBox.Ok).setObjectName("Primary")
        bb.button(QDialogButtonBox.Cancel).setText("Huỷ")
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._frames, self._fi = [], 0
        self._timer = QTimer(self)
        self._timer.setInterval(160)
        self._timer.timeout.connect(self._tick)
        self._method()

    # ------------------------------------------------------------ 1. mẫu
    def _page_mau(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(label("Chữ trên bìa theo bố cục của mẫu giao diện. Dòng đầu là tiêu đề lớn, các dòng sau là dòng "
                          "phụ. Chữ hiện theo từng từ khi giọng đọc tới.", "Muted", True))
        self.m_kicker = QLineEdit(self.cv.get("kicker", "") if self.cv.get("mode") == "mau" else "")
        self.m_kicker.setPlaceholderText("Nhãn nhỏ phía trên, ví dụ PHẦN 1 (để trống nếu không cần)")
        v.addWidget(field("Nhãn", self.m_kicker))
        self.m_lines = QPlainTextEdit()
        lines = self.cv.get("lines") or [{"text": self.sc.get("title") or "", "role": "title"}]
        self.m_lines.setPlainText("\n".join(ln.get("text", "") for ln in lines))
        self.m_lines.setFixedHeight(110)
        v.addWidget(field("Chữ trên bìa", self.m_lines))
        self.m_logo = QLineEdit(self.cv.get("logo", "") if self.cv.get("mode") != "boc" else "")
        self.m_logo.setPlaceholderText("Để trống: dùng logo trong Cài đặt")
        lr = QHBoxLayout()
        lr.addWidget(self.m_logo, 1)
        lr.addWidget(button("Chọn logo…", "", lambda: self._pick(self.m_logo)))
        lw = QWidget()
        lw.setLayout(lr)
        v.addWidget(field("Logo", lw))
        v.addStretch(1)
        return w

    def _pick(self, edit):
        f, _ = QFileDialog.getOpenFileName(self, "Chọn ảnh", "", IMG_FILTER)
        if f:
            edit.setText(_copy_in(self.p, f))

    # ------------------------------------------------------------ 2. ảnh nền
    def _page_nen(self):
        w = QWidget()
        h = QHBoxLayout(w)
        left = QVBoxLayout()
        self.n_canvas = Canvas()
        left.addWidget(self.n_canvas)
        left.addWidget(label("Kéo chữ, logo để đặt vị trí. Chọn một dòng để sửa chữ, cỡ, màu, kiểu chữ.", "Muted", True))
        left.addStretch(1)
        h.addLayout(left)
        right = QVBoxLayout()
        right.addWidget(button("Chọn ảnh nền (chưa có chữ)…", "", self._pick_bg))
        br = QHBoxLayout()
        br.addWidget(button("Chọn logo…", "", self._pick_logo))
        br.addWidget(button("Bỏ logo", "", self._drop_logo))
        right.addLayout(br)
        self.n_list = QListWidget()
        self.n_list.setFixedHeight(120)
        self.n_list.currentRowChanged.connect(self._sel_line)
        right.addWidget(field("Các dòng chữ", self.n_list))
        lr = QHBoxLayout()
        lr.addWidget(button("＋ Thêm dòng", "", self._add_line))
        lr.addWidget(button("Bỏ dòng", "Danger", self._del_line))
        right.addLayout(lr)
        self.n_text = QLineEdit()
        self.n_text.textEdited.connect(lambda t: self._set("text", t))
        right.addWidget(field("Chữ", self.n_text))
        self.n_size = QDoubleSpinBox()
        self.n_size.setRange(2, 30)
        self.n_size.setSuffix(" % chiều cao")
        self.n_size.valueChanged.connect(lambda v: self._set("size", round(v / 100, 4)))
        right.addWidget(field("Cỡ chữ", self.n_size))
        self.n_fam = QComboBox()
        for k, t in FAMS:
            self.n_fam.addItem(t, k)
        self.n_fam.activated.connect(lambda _: self._set("family", self.n_fam.currentData()))
        right.addWidget(field("Kiểu chữ", self.n_fam))
        self.n_color = QPushButton("Màu chữ")
        self.n_color.clicked.connect(self._color)
        right.addWidget(self.n_color)
        self.n_logo_h = QDoubleSpinBox()
        self.n_logo_h.setRange(3, 60)
        self.n_logo_h.setSuffix(" % chiều cao")
        self.n_logo_h.valueChanged.connect(self._logo_size)
        right.addWidget(field("Cỡ logo", self.n_logo_h))
        right.addStretch(1)
        rw = QWidget()
        rw.setLayout(right)
        from .widgets import scroll_page
        h.addWidget(scroll_page(rw), 1)
        self.n_items, self.n_logo_item = [], None
        nen = self.cv if self.cv.get("mode") == "nen" else {"mode": "nen", "lines": []}
        self.n_cv = copy.deepcopy(nen)
        return w

    def _n_build(self):
        c = self.n_canvas
        for it in self.n_items:
            c.sc.removeItem(it)
        if self.n_logo_item:
            c.sc.removeItem(self.n_logo_item)
        self.n_items, self.n_logo_item = [], None
        c.set_bg(self.n_cv.get("bg", ""))
        for ln in self.n_cv.setdefault("lines", []):
            ln.setdefault("x", 0.5)
            ln.setdefault("y", 0.5)
            ln.setdefault("size", 0.07)
            it = TextItem(ln, lambda: None)
            c.sc.addItem(it)
            self.n_items.append(it)
        if self.n_cv.get("logo") and os.path.exists(self.n_cv["logo"]):
            box = self.n_cv.setdefault("logo_box", {"x": 0.5, "y": 0.15, "h": 0.16})
            self.n_logo_item = LogoItem(self.n_cv["logo"], box, lambda: None)
            c.sc.addItem(self.n_logo_item)
            self.n_logo_h.blockSignals(True)
            self.n_logo_h.setValue(float(box.get("h", 0.16)) * 100)
            self.n_logo_h.blockSignals(False)
        self.n_list.clear()
        for ln in self.n_cv["lines"]:
            self.n_list.addItem(ln.get("text", ""))
        if self.n_cv["lines"]:
            self.n_list.setCurrentRow(0)

    def _cur(self):
        i = self.n_list.currentRow()
        return i if 0 <= i < len(self.n_cv.get("lines", [])) else -1

    def _sel_line(self, i):
        if i < 0 or i >= len(self.n_cv.get("lines", [])):
            return
        ln = self.n_cv["lines"][i]
        self.n_text.setText(ln.get("text", ""))
        self.n_size.blockSignals(True)
        self.n_size.setValue(float(ln.get("size", 0.07)) * 100)
        self.n_size.blockSignals(False)
        j = self.n_fam.findData(ln.get("family") or "montserrat")
        self.n_fam.setCurrentIndex(max(0, j))
        self.n_color.setStyleSheet(f"background:{ln.get('color') or '#ffffff'}; color:#000;")

    def _set(self, key, val):
        i = self._cur()
        if i < 0:
            return
        self.n_cv["lines"][i][key] = val
        self.n_items[i].refresh()
        if key == "text":
            self.n_list.item(i).setText(val)

    def _color(self):
        i = self._cur()
        if i < 0:
            return
        c = QColorDialog.getColor(QColor(self.n_cv["lines"][i].get("color") or "#ffffff"), self, "Màu chữ")
        if c.isValid():
            self._set("color", c.name())
            self.n_color.setStyleSheet(f"background:{c.name()}; color:#000;")

    def _add_line(self):
        self.n_cv.setdefault("lines", []).append({"text": "Chữ mới", "x": 0.5, "y": 0.5 + 0.1 * len(self.n_cv["lines"]) % 0.4,
                                                  "size": 0.07, "color": "#ffffff", "family": "montserrat",
                                                  "role": "title"})
        self._n_build()
        self.n_list.setCurrentRow(len(self.n_cv["lines"]) - 1)

    def _del_line(self):
        i = self._cur()
        if i >= 0:
            del self.n_cv["lines"][i]
            self._n_build()

    def _pick_bg(self):
        f, _ = QFileDialog.getOpenFileName(self, "Chọn ảnh nền (chưa có chữ)", "", IMG_FILTER)
        if f:
            self.n_cv["bg"] = _copy_in(self.p, f)
            self._n_build()

    def _pick_logo(self):
        f, _ = QFileDialog.getOpenFileName(self, "Chọn logo (nên là PNG nền trong suốt)", "", IMG_FILTER)
        if f:
            self.n_cv["logo"] = _copy_in(self.p, f)
            self.n_cv["use_brand_logo"] = False
            self._n_build()

    def _drop_logo(self):
        self.n_cv.pop("logo", None)
        self.n_cv["use_brand_logo"] = False
        self._n_build()

    def _logo_size(self, v):
        if self.n_logo_item:
            self.n_logo_item.box["h"] = round(v / 100, 4)
            self.n_logo_item.refresh()

    # ------------------------------------------------------------ 3. bóc lớp
    def _page_boc(self):
        w = QWidget()
        h = QHBoxLayout(w)
        left = QVBoxLayout()
        self.b_tabs = QTabWidget()
        self.b_canvas = Canvas()
        self.b_tabs.addTab(self.b_canvas, "Vùng cần bóc")
        self.b_bg = QLabel()
        self.b_bg.setFixedSize(CW, CH)
        self.b_tabs.addTab(self.b_bg, "Nền đã vá")
        self.b_layers = QListWidget()
        self.b_layers.setViewMode(QListWidget.IconMode)
        self.b_layers.setIconSize(QPixmap(150, 60).size())
        self.b_layers.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.b_tabs.addTab(self.b_layers, "Các lớp")
        left.addWidget(self.b_tabs)
        self.b_status = label("", "Muted", True)
        left.addWidget(self.b_status)
        h.addLayout(left)
        right = QVBoxLayout()
        right.addWidget(button("Chọn bìa hoàn chỉnh…", "", self._pick_full))
        right.addWidget(label("Bước 1. Tìm vùng chữ, logo, hình trang trí. AI chỉ chỉ vị trí và đọc chữ; không có AI "
                              "thì tool tự tìm trên máy, anh khoanh thêm hoặc sửa tay.", "Muted", True))
        fr = QHBoxLayout()
        fr.addWidget(button("Tìm bằng AI", "", lambda: self._find(True)))
        fr.addWidget(button("Tìm trên máy", "", lambda: self._find(False)))
        right.addLayout(fr)
        rr = QHBoxLayout()
        rr.addWidget(button("＋ Chữ", "", lambda: self._add_region("text")))
        rr.addWidget(button("＋ Logo", "", lambda: self._add_region("logo")))
        rr.addWidget(button("＋ Hình", "", lambda: self._add_region("deco"), "Thêm vùng hình trang trí"))
        right.addLayout(rr)
        er = QHBoxLayout()
        self.b_w = QDoubleSpinBox()
        self.b_w.setRange(4, 4000)
        self.b_w.setPrefix("rộng ")
        self.b_h = QDoubleSpinBox()
        self.b_h.setRange(4, 4000)
        self.b_h.setPrefix("cao ")
        self.b_w.valueChanged.connect(self._resize_region)
        self.b_h.valueChanged.connect(self._resize_region)
        er.addWidget(self.b_w)
        er.addWidget(self.b_h)
        right.addLayout(er)
        self.b_text = QLineEdit()
        self.b_text.setPlaceholderText("Chữ trong vùng (để chia từ đúng)")
        self.b_text.textEdited.connect(self._region_text)
        right.addWidget(self.b_text)
        right.addWidget(button("Bỏ vùng chọn", "Danger", self._del_region))
        right.addWidget(label("Bước 2. Bóc lớp, vá nền, tự kiểm.", "Muted", True))
        right.addWidget(button("Bóc lớp", "Primary", self._split))
        right.addWidget(label("Sửa lớp (thẻ Các lớp, chọn rồi bấm):", "Muted", True))
        lr = QHBoxLayout()
        lr.addWidget(button("Gộp", "", self._merge, "Gộp các lớp đang chọn thành một"))
        lr.addWidget(button("Tách", "", self._split_one, "Tách lớp đang chọn làm hai ở khoảng trống"))
        lr.addWidget(button("Bỏ lớp", "Danger", self._drop_layer, "Lớp bỏ đi không hiện trong video"))
        right.addLayout(lr)
        right.addWidget(button("Gõ lại chữ", "Gold", self._retype,
                               "Dùng nền đã vá và gõ chữ mới (khi chữ tách ra bị lem hoặc cần sửa nội dung)"))
        right.addStretch(1)
        rw = QWidget()
        rw.setLayout(right)
        from .widgets import scroll_page
        h.addWidget(scroll_page(rw), 1)
        self.b_cv = copy.deepcopy(self.cv) if self.cv.get("mode") == "boc" else {"mode": "boc"}
        self.b_regions = copy.deepcopy(self.b_cv.get("regions") or [])
        self.b_items = []
        self.b_canvas.sc.selectionChanged.connect(self._sel_region)
        return w

    def _scale(self):
        p = self.b_cv.get("orig")
        if not p or not os.path.exists(p):
            return 1.0, (0, 0)
        pm = QPixmap(p)
        s = max(CW / pm.width(), CH / pm.height())
        return s, ((pm.width() * s - CW) / 2, (pm.height() * s - CH) / 2)

    def _b_build(self):
        c = self.b_canvas
        for it in self.b_items:
            c.sc.removeItem(it)
        self.b_items = []
        c.set_bg(self.b_cv.get("orig", ""))
        s, (ox, oy) = self._scale()
        c.bg.setPos(0, 0)
        for r in self.b_regions:
            it = RegionItem(r, s)
            it.moveBy(-ox, -oy)
            it._off = (ox, oy)
            c.sc.addItem(it)
            self.b_items.append(it)
        self._b_result()

    def _sync_regions(self):
        for it in self.b_items:
            ox, oy = it._off
            it.moveBy(ox, oy)
            it.sync()
            it.moveBy(-ox, -oy)

    def _pick_full(self):
        f, _ = QFileDialog.getOpenFileName(self, "Chọn bìa hoàn chỉnh (đã có chữ, logo)", "", IMG_FILTER)
        if f:
            self.b_cv = {"mode": "boc", "orig": _copy_in(self.p, f)}
            self.b_regions = []
            self._b_build()
            self._find(False)

    def _find(self, use_ai):
        if not self.b_cv.get("orig"):
            info(self, "Chưa có bìa", "Anh chọn bìa hoàn chỉnh trước.")
            return
        from ..story import cover_split as CS
        path = self.b_cv["orig"]
        if use_ai:
            from ..pipeline import Hooks, Steps
            cfg = self.state.cfg
            p = self.p

            def job():
                st = Steps(p, cfg, Hooks())
                with st.media_ai():
                    return CS.ai_regions(st.gem(), st.model("fast"), path)
        else:
            def job():
                return CS.find_text_regions(CS.load(path))
        self.b_status.setText("Đang tìm vùng…")
        t = Bg(job, self)
        t.done.connect(self._found)
        t.error.connect(lambda m: self.b_status.setText("Không tìm được: " + m[:200]))
        self._job = t.start()

    def _found(self, regs):
        self.b_regions = list(regs or [])
        self.b_status.setText(f"Tìm thấy {len(self.b_regions)} vùng. Kéo để sửa, thêm vùng còn thiếu, rồi bấm Bóc lớp."
                              if self.b_regions else "Chưa tìm thấy vùng nào. Anh khoanh tay bằng nút ＋.")
        self._b_build()

    def _add_region(self, kind):
        if not self.b_cv.get("orig"):
            return
        self._sync_regions()
        pm = QPixmap(self.b_cv["orig"])
        w, h = pm.width(), pm.height()
        bw, bh = (w * 0.5, h * 0.12) if kind == "text" else (h * 0.2, h * 0.2)
        self.b_regions.append({"kind": kind, "box": [int(w / 2 - bw / 2), int(h / 2 - bh / 2), int(bw), int(bh)]})
        self._b_build()

    def _sel_item(self):
        sel = [it for it in self.b_items if it.isSelected()]
        return sel[0] if sel else None

    def _sel_region(self):
        it = self._sel_item()
        if not it:
            return
        self._sync_regions()
        for sp, v in ((self.b_w, it.reg["box"][2]), (self.b_h, it.reg["box"][3])):
            sp.blockSignals(True)
            sp.setValue(v)
            sp.blockSignals(False)
        self.b_text.setText(it.reg.get("text", ""))

    def _resize_region(self, *_):
        it = self._sel_item()
        if it:
            it.setRect(0, 0, self.b_w.value() * it.k, self.b_h.value() * it.k)
            self._sync_regions()

    def _region_text(self, t):
        it = self._sel_item()
        if it:
            it.reg["text"] = t

    def _del_region(self):
        it = self._sel_item()
        if it:
            self._sync_regions()
            self.b_regions.remove(it.reg)
            self._b_build()

    def _split(self):
        if not self.b_cv.get("orig"):
            info(self, "Chưa có bìa", "Anh chọn bìa hoàn chỉnh trước.")
            return
        self._sync_regions()
        if not any(r.get("kind") == "text" for r in self.b_regions):
            info(self, "Chưa có vùng chữ", "Anh tìm hoặc khoanh ít nhất một vùng chữ.")
            return
        from ..story import cover_split as CS
        out = os.path.join(self.p.folder, "covers", f"boc_{self.sc.get('id', self.idx)}_{int(time.time())}")
        orig, regs = self.b_cv["orig"], copy.deepcopy(self.b_regions)
        self.b_status.setText("Đang bóc lớp, vá nền, tự kiểm…")
        t = Bg(lambda: CS.split(orig, regs, out), self)
        t.done.connect(self._split_done)
        t.error.connect(lambda m: self.b_status.setText("Bóc lỗi: " + m[:200]))
        self._job = t.start()

    def _split_done(self, res):
        self.b_cv = res
        self.b_regions = res.get("regions") or self.b_regions
        self._b_build()
        self.b_tabs.setCurrentIndex(1)

    def _b_result(self):
        r = self.b_cv
        self.b_layers.clear()
        if r.get("clean_bg") and os.path.exists(r["clean_bg"]):
            self.b_bg.setPixmap(_cover_pix(r["clean_bg"]))
        else:
            self.b_bg.clear()
        for i, L in enumerate(r.get("layers") or []):
            pm = QPixmap(L["path"])
            name = {"text": "Chữ", "logo": "Logo", "deco": "Trang trí"}.get(L["kind"], L["kind"])
            if L["kind"] == "text":
                name += f" {L.get('line', 0) + 1}.{L.get('word', 0) + 1} {L.get('text', '')}"
            if L.get("off"):
                name = "(bỏ) " + name
            bg = QPixmap(pm.size())
            bg.fill(QColor("#555"))
            from PySide6.QtGui import QPainter
            pa = QPainter(bg)
            pa.drawPixmap(0, 0, pm)
            pa.end()
            it = QListWidgetItem(bg.scaled(150, 60, Qt.KeepAspectRatio, Qt.SmoothTransformation), name)
            it.setData(Qt.UserRole, i)
            self.b_layers.addItem(it)
        ck = r.get("check")
        if ck:
            if r.get("ok"):
                self.b_status.setText(f"Bóc sạch: ghép lại giống bìa gốc ({ck.get('psnr')} dB), nền đã vá không còn "
                                      f"vết chữ. {sum(1 for L in r.get('layers') or [] if L['kind'] == 'text')} lớp chữ.")
            else:
                self.b_status.setText(f"Chưa bóc sạch: {ck.get('why')}. Video sẽ dùng nguyên bìa gốc với hiệu ứng nhẹ "
                                      "(phóng chậm, ánh sáng, bụi sáng). Anh có thể khoanh lại vùng, hoặc bấm Gõ lại chữ.")

    def _sel_layers(self):
        return sorted(it.data(Qt.UserRole) for it in self.b_layers.selectedItems())

    def _merge(self):
        from ..story import cover_split as CS
        idx = self._sel_layers()
        if len(idx) >= 2:
            self.b_cv = CS.merge_layers(self.b_cv, idx)
            CS.save(self.b_cv)
            self._b_result()

    def _split_one(self):
        from ..story import cover_split as CS
        idx = self._sel_layers()
        if len(idx) == 1:
            self.b_cv = CS.split_layer(self.b_cv, idx[0])
            CS.save(self.b_cv)
            self._b_result()

    def _drop_layer(self):
        from ..story import cover_split as CS
        for i in self._sel_layers():
            L = self.b_cv["layers"][i]
            L["off"] = not L.get("off")
        CS.save(self.b_cv)
        self._b_result()

    def _retype(self):
        from ..story import cover_split as CS
        if not self.b_cv.get("clean_bg"):
            info(self, "Chưa bóc lớp", "Anh bấm Bóc lớp trước, rồi mới gõ lại chữ trên nền đã vá.")
            return
        self.n_cv = CS.retype(self.b_cv)
        self.method.set_value("nen")
        self._method()

    # ------------------------------------------------------------ chung
    def _method(self):
        m = self.method.value() or "mau"
        self.pages.setCurrentIndex({"mau": 0, "nen": 1, "boc": 2}[m])
        if m == "nen":
            self._n_build()
        elif m == "boc":
            self._b_build()

    def result(self) -> dict:
        m = self.method.value() or "mau"
        if m == "mau":
            lines = [x.strip() for x in self.m_lines.toPlainText().splitlines() if x.strip()]
            cv = {"mode": "mau", "lines": [{"text": t, "role": "title" if i == 0 else "sub"} for i, t in enumerate(lines)]}
            if self.m_kicker.text().strip():
                cv["kicker"] = self.m_kicker.text().strip()
            elif self.sc.get("layout") == "bia":
                cv["kicker"] = ""
            if self.m_logo.text().strip():
                cv["logo"] = self.m_logo.text().strip()
            return cv
        if m == "nen":
            return copy.deepcopy(self.n_cv)
        self._sync_regions()
        cv = copy.deepcopy(self.b_cv)
        cv["regions"] = copy.deepcopy(self.b_regions)
        return cv

    def preview(self):
        from .media_preview import scene_frames, to_pixmap
        cv = self.result()
        self.prev_btn.setEnabled(False)
        self.prev_btn.setText("Đang dựng…")
        p, sc = self.p, copy.deepcopy(self.sc)
        t = Bg(lambda: scene_frames(p, sc, cv, 14, 320), self)

        def done(fr):
            self.prev_btn.setEnabled(True)
            self.prev_btn.setText("▶ Xem chuyển động")
            self._frames = [to_pixmap(f) for f in fr]
            self._fi = 0
            self._timer.start()

        def fail(m):
            self.prev_btn.setEnabled(True)
            self.prev_btn.setText("▶ Xem chuyển động")
            info(self, "Không xem trước được", m)
        t.done.connect(done)
        t.error.connect(fail)
        self._job = t.start()

    def _tick(self):
        if not self._frames:
            return
        self.prev.setPixmap(self._frames[self._fi % len(self._frames)].scaledToHeight(96, Qt.SmoothTransformation))
        self._fi += 1

    def _accept(self):
        cv = self.result()
        if cv["mode"] == "boc" and cv.get("layers") is None:
            info(self, "Chưa bóc lớp", "Anh bấm Bóc lớp trước, hoặc chọn cách làm bìa khác.")
            return
        self.cv = cv
        self.accept()


_ = (paths, QRectF)
