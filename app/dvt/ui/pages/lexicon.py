"""Từ điển đọc: tra bộ từ có sẵn, thêm cách đọc riêng của anh, thử đọc một câu."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QHBoxLayout, QHeaderView, QLineEdit, QPlainTextEdit,
                               QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ...text import lexicon as L
from ...text import normalize
from ..base import Page, ask, button, label
from ..widgets import Card


class LexiconPage(Page):
    need_project = False

    def __init__(self, state):
        super().__init__(state, "Công cụ", "Từ điển đọc",
                         f"Có sẵn {L.count():,} mục: đơn vị, tiền tệ, viết tắt, tỉnh thành, quốc gia, thương hiệu, "
                         "tên người nước ngoài, từ mượn. Từ của anh luôn được ưu tiên. AI viết lời đọc theo từ điển này."
                         .replace(",", "."))
        split = QSplitter(Qt.Horizontal)
        self.lay.addWidget(split, 1)

        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.q = QLineEdit()
        self.q.setPlaceholderText("Tìm chữ viết hoặc cách đọc, ví dụ: km, VKSND, Facebook…")
        self.q.textChanged.connect(self.search)
        row.addWidget(self.q, 3)
        self.cat = QComboBox()
        self.cat.addItem("Mọi nhóm", "")
        for k, v in L.CATEGORIES.items():
            self.cat.addItem(v, k)
        self.cat.activated.connect(lambda _: self.search())
        row.addWidget(self.cat, 2)
        lv.addLayout(row)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Chữ viết", "Cách đọc", "Nhóm", "Ghi chú"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 160)
        self.table.setColumnWidth(1, 220)
        self.table.setColumnWidth(2, 150)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.itemDoubleClicked.connect(self.copy_to_mine)
        self.table.setToolTip("Bấm đúp để chép sang Từ của anh và sửa cách đọc")
        lv.addWidget(self.table, 1)
        self.count = label("", "Muted")
        lv.addWidget(self.count)
        split.addWidget(left)

        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        mc = Card("Từ của anh", "Chữ viết đúng như trong lời thoại, cách đọc viết bằng tiếng Việt có dấu. "
                                "Ví dụ: Grab → gờ-ráp, TP.HCM → thành phố Hồ Chí Minh.")
        add = QHBoxLayout()
        self.k = QLineEdit()
        self.k.setPlaceholderText("Chữ viết")
        self.v = QLineEdit()
        self.v.setPlaceholderText("Cách đọc")
        self.v.returnPressed.connect(self.add)
        add.addWidget(self.k, 1)
        add.addWidget(self.v, 2)
        add.addWidget(button("Thêm", "Primary", self.add))
        mc.lay.addLayout(add)
        self.mine = QTableWidget(0, 2)
        self.mine.setHorizontalHeaderLabels(["Chữ viết", "Cách đọc"])
        self.mine.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.mine.verticalHeader().setVisible(False)
        self.mine.itemChanged.connect(self.mine_edited)
        mc.lay.addWidget(self.mine, 1)
        mc.lay.addWidget(button("Xoá dòng đang chọn", "Danger", self.remove))
        rv.addWidget(mc, 3)
        tc = Card("Thử đọc", "Gõ một câu có số, đơn vị, ngày tháng, viết tắt để xem máy sẽ đọc thế nào.")
        self.test = QPlainTextEdit()
        self.test.setPlaceholderText("Ví dụ: Ngày 12/3/2024, VKSND TP.HCM truy tố 3 bị can chiếm đoạt 1,5 tỷ đồng "
                                     "qua 120 tài khoản Facebook, quãng đường 35km.")
        self.test.setMaximumHeight(110)
        self.test.textChanged.connect(self.try_read)
        tc.lay.addWidget(self.test)
        self.out = label("", "", True)
        self.out.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.out.setStyleSheet("color: #f2b84b; font-size: 15px;")
        tc.lay.addWidget(self.out)
        rv.addWidget(tc, 2)
        split.addWidget(right)
        split.setSizes([620, 480])
        self._loading = False

    def reload(self):
        self.search()
        self.fill_mine()
        self.try_read()

    @property
    def user(self) -> dict:
        return self.state.cfg.setdefault("user_dict", {})

    def lex(self):
        return normalize.lexicon(self.user)

    def search(self, *_):
        ents = self.lex().search(self.q.text(), self.cat.currentData() or "", limit=800)
        self.table.setRowCount(len(ents))
        for r, e in enumerate(ents):
            for c, t in enumerate((e.key, e.reading, L.CATEGORIES.get(e.cat, e.cat), e.note)):
                it = QTableWidgetItem(t)
                if c == 1:
                    it.setForeground(Qt.yellow if e.cat == "cua-anh" else Qt.white)
                self.table.setItem(r, c, it)
        self.count.setText(f"{len(ents)} mục" + (" (hiện tối đa 800)" if len(ents) >= 800 else ""))

    def fill_mine(self):
        self._loading = True
        items = sorted(self.user.items(), key=lambda kv: kv[0].lower())
        self.mine.setRowCount(len(items))
        for r, (k, v) in enumerate(items):
            self.mine.setItem(r, 0, QTableWidgetItem(k))
            self.mine.setItem(r, 1, QTableWidgetItem(str(v)))
        self._loading = False

    def changed(self):
        self.state.save_cfg()
        self.search()
        self.try_read()

    def add(self):
        k, v = self.k.text().strip(), self.v.text().strip()
        if not k or not v:
            return
        self.user[k] = v
        self.k.clear()
        self.v.clear()
        self.fill_mine()
        self.changed()
        self.k.setFocus()

    def copy_to_mine(self, it):
        r = it.row()
        self.k.setText(self.table.item(r, 0).text())
        self.v.setText(self.table.item(r, 1).text())
        self.v.setFocus()
        self.v.selectAll()

    def mine_edited(self, it):
        if self._loading:
            return
        d = {}
        for r in range(self.mine.rowCount()):
            a, b = self.mine.item(r, 0), self.mine.item(r, 1)
            if a and b and a.text().strip() and b.text().strip():
                d[a.text().strip()] = b.text().strip()
        self.state.cfg["user_dict"] = d
        self.changed()

    def remove(self):
        rows = sorted({i.row() for i in self.mine.selectedItems()}, reverse=True)
        if not rows or not ask(self, "Xoá", f"Xoá {len(rows)} từ khỏi Từ của anh?"):
            return
        for r in rows:
            k = self.mine.item(r, 0).text().strip()
            self.user.pop(k, None)
        self.fill_mine()
        self.changed()

    def try_read(self):
        t = self.test.toPlainText().strip()
        if not t:
            self.out.setText("")
            return
        style = "ngàn" if self.state.cfg["content"].get("number_style") == "ngan" else "nghìn"
        try:
            self.out.setText(normalize.Normalizer(self.user, style).spoken(t))
        except Exception as e:  # noqa: BLE001
            self.out.setText(f"Lỗi: {e}")
