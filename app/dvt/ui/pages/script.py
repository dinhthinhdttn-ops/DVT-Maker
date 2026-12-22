"""Kịch bản: danh sách cảnh bên trái, sửa cảnh bên phải (lời hiện, lời đọc, nguồn, đạo cụ, camera, tông màu)."""
from __future__ import annotations

import copy
import json

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QHBoxLayout, QHeaderView, QInputDialog,
                               QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QSplitter, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from ...story import styles as S
from ...story.project import new_sentence
from ...text import normalize, vncheck
from ..base import Page, ask, button, info, label
from ..widgets import Card, FieldGrid, field

YELLOW = QColor("#4a3a12")


def combo(group: str, order: list[str]) -> QComboBox:
    c = QComboBox()
    for k in order:
        c.addItem(S.label(group, k), k)
    return c


class ScriptPage(Page):
    def __init__(self, state):
        super().__init__(state, "Bước 2", "Kịch bản",
                         "Lời hiện là chữ trên phụ đề. Lời đọc là chữ đưa cho giọng đọc: số, đơn vị, từ mượn đã viết "
                         "ra cách đọc. Ô tô vàng là chữ chưa phải âm tiếng Việt.")
        self.actions.addWidget(button("↶", "", self.undo, "Hoàn tác (Ctrl+Z)"))
        self.actions.addWidget(button("↷", "", self.redo, "Làm lại (Ctrl+Y)"))
        self.write_btn = button("Viết kịch bản bằng AI", "Primary", self.write)
        self.actions.addWidget(self.write_btn)
        self.actions.addWidget(button("Sang giọng đọc  →", "Gold", lambda: self.state.goto.emit("voice", {})))
        QShortcut(QKeySequence.Undo, self, self.undo)
        QShortcut(QKeySequence.Redo, self, self.redo)
        self.cur = -1
        self._loading = False
        self._dirty = QTimer(self)
        self._dirty.setSingleShot(True)
        self._dirty.setInterval(600)
        self._dirty.timeout.connect(self.commit)

        top = QHBoxLayout()
        self.hook = QLineEdit()
        self.hook.setPlaceholderText("Câu móc mở đầu")
        top.addWidget(field("Câu mở đầu (móc)", self.hook), 3)
        self.warning = QLineEdit()
        self.warning.setPlaceholderText("Vd: Vụ án đã xét xử phúc thẩm năm 2024")
        top.addWidget(field("Dòng nhắc tình trạng vụ việc", self.warning), 2)
        self.lay.addLayout(top)

        # chữ Gemini đang viết, hiện dần khi viết kịch bản hoặc viết lại một cảnh
        self.live_box = QPlainTextEdit()
        self.live_box.setObjectName("LiveWriting")
        self.live_box.setReadOnly(True)
        self.live_box.setMinimumHeight(150)
        self.live_box.setMaximumHeight(230)
        self.live_box.setVisible(False)
        self.lay.addWidget(self.live_box)

        split = QSplitter(Qt.Horizontal)
        self.lay.addWidget(split, 1)
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 6, 0)
        self.list = QListWidget()
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        self.list.model().rowsMoved.connect(self.moved)
        self.list.currentRowChanged.connect(self.select)
        lv.addWidget(self.list, 1)
        r = QHBoxLayout()
        r.addWidget(button("＋ Cảnh", "", self.add_scene))
        r.addWidget(button("Nhân đôi", "", self.dup_scene))
        r.addWidget(button("Xoá", "Danger", self.del_scene))
        lv.addLayout(r)
        self.total = label("", "Muted")
        lv.addWidget(self.total)
        split.addWidget(left)

        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(6, 0, 0, 0)
        row = QHBoxLayout()
        self.s_title = QLineEdit()
        row.addWidget(field("Tên cảnh", self.s_title), 2)
        self.hit = QCheckBox("Cảnh kịch tính")
        self.hit.setToolTip("Có tiếng trống, viền đen điện ảnh, con dấu đóng xuống đúng câu chốt.")
        row.addWidget(self.hit)
        rv.addLayout(row)
        grid = FieldGrid(5, 150)
        self.style = combo("style", S.STYLE_ORDER)
        self.tone = combo("tone", S.TONE_ORDER)
        self.camera = combo("camera", S.CAMERA_ORDER)
        self.frame = combo("frame", S.FRAME_ORDER)
        self.trans = combo("transition", S.TRANSITION_ORDER)
        for lb, w in (("Kiểu dựng", self.style), ("Tông màu", self.tone), ("Camera", self.camera),
                      ("Khung", self.frame), ("Chuyển cảnh vào", self.trans)):
            grid.add(field(lb, w))
        rv.addWidget(grid)

        vsplit = QSplitter(Qt.Vertical)
        rv.addWidget(vsplit, 1)
        sw = QWidget()
        sv = QVBoxLayout(sw)
        sv.setContentsMargins(0, 0, 0, 0)
        sv.addWidget(label("Lời trong cảnh", "H2"))
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Lời hiện (phụ đề)", "Lời đọc (cho giọng)", "Nguồn", "Từ nhấn"])
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setWordWrap(True)
        self.table.itemChanged.connect(self.cell_changed)
        sv.addWidget(self.table, 1)
        r = QHBoxLayout()
        r.addWidget(button("＋ Câu", "", self.add_sentence))
        r.addWidget(button("Xoá câu", "Danger", self.del_sentence))
        r.addWidget(button("Viết lại cách đọc", "", self.respell, "Viết lại cột Lời đọc từ Lời hiện theo Từ điển đọc"))
        r.addStretch(1)
        r.addWidget(button("Mở bài nguồn", "", self.open_sources,
                           "Mở bài báo của câu đang chọn để đối chiếu"))
        r.addWidget(button("Nhờ AI viết lại cảnh này…", "Gold", self.rewrite))
        sv.addLayout(r)
        vsplit.addWidget(sw)

        c = Card("Đạo cụ và ảnh", "Đạo cụ chính là thứ camera nhìn vào. Sửa nội dung trong ô bên dưới "
                                   "(dạng JSON). Bấm Mẫu để lấy khung có sẵn.")
        row = QHBoxLayout()
        self.prop = combo("prop", list(S.PROP_TYPES))
        row.addWidget(field("Đạo cụ chính", self.prop))
        row.addWidget(button("Mẫu", "", self.prop_template))
        self.img_prompt = QLineEdit()
        self.img_prompt.setPlaceholderText("Mô tả ảnh minh hoạ bằng tiếng Anh (không có mặt người thật)")
        row.addWidget(field("Ảnh minh hoạ cần vẽ", self.img_prompt), 3)
        c.lay.addLayout(row)
        self.prop_json = QPlainTextEdit()
        self.prop_json.setMinimumHeight(70)
        c.lay.addWidget(self.prop_json, 1)
        self.prop_err = label("", "Err")
        c.lay.addWidget(self.prop_err)
        vsplit.addWidget(c)
        vsplit.setSizes([380, 260])
        split.addWidget(right)
        split.setSizes([300, 900])

        for w in (self.s_title, self.hook, self.warning, self.img_prompt):
            w.textEdited.connect(self.dirty)
        for w in (self.style, self.tone, self.camera, self.frame, self.trans):
            w.activated.connect(self.dirty)
        self.hit.toggled.connect(self.dirty)
        self.prop.activated.connect(self.prop_changed)
        self.prop_json.textChanged.connect(self.dirty)
        state.runner.finished.connect(self._done)
        state.runner.event.connect(self._writing)
        state.runner.failed.connect(lambda n, m: self.live_box.setVisible(False) if n in ("script", "rewrite") else None)
        state.runner.stopped.connect(lambda n: self.live_box.setVisible(False) if n in ("script", "rewrite") else None)

    def _writing(self, kind, d):
        if kind != "writing" or d.get("stage") != "script":
            return
        from ..common import readable_partial
        txt = readable_partial(d.get("text", ""))
        if not txt:
            txt = "Gemini đang đọc nguồn và lên dàn ý…"
        self.live_box.setVisible(True)
        self.live_box.setPlainText("Gemini đang viết…\n" + txt + " ▌")
        sb = self.live_box.verticalScrollBar()
        sb.setValue(sb.maximum())

    # ------------------------------------------------------------ nạp
    def focus_args(self, args):
        if "scene" in args and args["scene"] is not None:
            self.cur = int(args["scene"])
            QTimer.singleShot(50, lambda: self.list.setCurrentRow(self.cur))

    def _done(self, name, res):
        if name in ("script", "rewrite"):
            self.live_box.setVisible(False)
            self.reload()

    def reload(self):
        self._loading = True
        sc = self.p.data.get("script") or {}
        self.hook.setText(sc.get("hook", ""))
        self.warning.setText(sc.get("warning", ""))
        self.list.clear()
        words = 0
        for i, s in enumerate(self.p.scenes):
            n = sum(len(x["display"].split()) for x in s.get("say", []) if isinstance(x, dict))
            words += n
            it = QListWidgetItem(f"{i + 1:02d}  {s.get('title', '')}\n     {S.label('style', s.get('style', 'desk'))}"
                                 f" · {n} chữ" + ("  ·  ★" if s.get("hit") else ""))
            self.list.addItem(it)
        self.total.setText(f"{len(self.p.scenes)} cảnh · {words} chữ · khoảng {words / 150:.1f} phút đọc"
                           if self.p.scenes else "Chưa có kịch bản. Bấm “Viết kịch bản bằng AI” hoặc ＋ Cảnh.")
        self.write_btn.setText("Viết lại toàn bộ bằng AI" if self.p.scenes else "Viết kịch bản bằng AI")
        self._loading = False
        if self.p.scenes:
            self.list.setCurrentRow(min(max(0, self.cur), len(self.p.scenes) - 1))
        else:
            self.cur = -1
            self.table.setRowCount(0)

    def select(self, row):
        if row < 0 or row >= len(self.p.scenes):
            return
        if not self._loading and self._dirty.isActive():
            self._dirty.stop()
            self.commit()
        self.cur = row
        self._loading = True
        sc = self.p.scenes[row]
        self.s_title.setText(sc.get("title", ""))
        self.hit.setChecked(bool(sc.get("hit")))
        for w, k, d in ((self.style, "style", "desk"), (self.tone, "tone", "night_lamp"), (self.camera, "camera", "push"),
                        (self.frame, "frame", "group"), (self.trans, "transition", "fly")):
            w.setCurrentIndex(max(0, w.findData(sc.get(k, d))))
        main = sc.get("main") or {}
        self.prop.setCurrentIndex(max(0, self.prop.findData(main.get("type", "note"))))
        self.prop_json.setPlainText(json.dumps({"main": main, "extras": sc.get("extras", [])}, ensure_ascii=False,
                                               indent=1))
        self.img_prompt.setText(sc.get("image_prompt", ""))
        self.fill_table(sc)
        self._loading = False

    def fill_table(self, sc):
        self.table.blockSignals(True)
        say = sc.get("say", [])
        self.table.setRowCount(len(say))
        for r, s in enumerate(say):
            if isinstance(s, str):
                s = new_sentence(s)
                say[r] = s
            self.table.setItem(r, 0, QTableWidgetItem(s["display"]))
            sp = QTableWidgetItem(s.get("spoken") or s["display"])
            bad = vncheck.foreign_words(sp.text())
            if bad:
                sp.setBackground(YELLOW)
                sp.setToolTip("Chưa phải âm tiếng Việt: " + ", ".join(bad) + "\nThêm vào Từ điển đọc hoặc sửa tay.")
            self.table.setItem(r, 1, sp)
            src_it = QTableWidgetItem(", ".join(s.get("sources") or []))
            by_id = {x["id"]: x for x in self.p.data.get("sources", [])}
            tips = [f"{i}: {by_id[i].get('outlet', '')} – {by_id[i].get('title', '')}" for i in (s.get("sources") or [])
                    if i in by_id]
            if tips:
                src_it.setToolTip("\n".join(tips) + "\nBấm Mở bài nguồn để mở bài báo")
            self.table.setItem(r, 2, src_it)
            self.table.setItem(r, 3, QTableWidgetItem(", ".join(s.get("keywords") or [])))
            if not s.get("sources"):
                self.table.item(r, 2).setBackground(QColor("#3a1a1f"))
                self.table.item(r, 2).setToolTip("Câu chưa có nguồn")
        self.table.resizeRowsToContents()
        self.table.blockSignals(False)

    def open_sources(self, row=None, col=None):
        """Mở bài báo của câu đang chọn trong trình duyệt để đối chiếu."""
        if col is not None and col != 2:
            return
        if self.cur < 0 or self.cur >= len(self.p.scenes):
            return
        r = row if isinstance(row, int) else self.table.currentRow()
        say = self.p.scenes[self.cur].get("say", [])
        if not (0 <= r < len(say)):
            info(self, "Chọn một câu", "Anh chọn một câu trong bảng rồi bấm Mở bài nguồn.")
            return
        ids = say[r].get("sources") or []
        urls = [x.get("url") for x in self.p.data.get("sources", []) if x["id"] in ids and x.get("url")]
        if not urls:
            info(self, "Không có link", "Câu này chưa gắn nguồn có link (nguồn là file hoặc chưa có nguồn).")
            return
        from ..common import open_url
        for u in urls[:3]:
            open_url(u)

    # ------------------------------------------------------------ ghi
    def dirty(self, *_):
        if not self._loading:
            self._dirty.start()

    def commit(self):
        if not self.p or self.cur < 0 or self.cur >= len(self.p.scenes):
            return
        self.p.snapshot()
        script = self.p.data["script"]
        script["hook"] = self.hook.text().strip()
        script["warning"] = self.warning.text().strip()
        sc = self.p.scenes[self.cur]
        sc["title"] = self.s_title.text().strip()
        sc["hit"] = self.hit.isChecked()
        sc["style"], sc["tone"], sc["camera"] = (self.style.currentData(), self.tone.currentData(),
                                                 self.camera.currentData())
        sc["frame"], sc["transition"] = self.frame.currentData(), self.trans.currentData()
        sc["image_prompt"] = self.img_prompt.text().strip()
        try:
            d = json.loads(self.prop_json.toPlainText() or "{}")
            main = d.get("main") or {}
            if main.get("type") not in S.PROP_TYPES:
                raise ValueError("kiểu đạo cụ không có")
            sc["main"] = main
            sc["extras"] = [e for e in d.get("extras", []) if isinstance(e, dict) and e.get("type") in S.PROP_TYPES][:3]
            self.prop_err.setText("")
        except Exception as e:  # noqa: BLE001
            self.prop_err.setText(f"Ô đạo cụ chưa đúng dạng, chưa lưu phần này ({e}).")
        self.state.touch("script")
        it = self.list.item(self.cur)
        if it:
            n = sum(len(x["display"].split()) for x in sc.get("say", []))
            it.setText(f"{self.cur + 1:02d}  {sc.get('title', '')}\n     {S.label('style', sc['style'])} · {n} chữ"
                       + ("  ·  ★" if sc.get("hit") else ""))

    def cell_changed(self, item):
        if self._loading or self.cur < 0:
            return
        self.p.snapshot()
        sc = self.p.scenes[self.cur]
        s = sc["say"][item.row()]
        txt = item.text().strip()
        c = item.column()
        if c == 0:
            s["display"] = txt
            if not s.get("edited"):
                s["spoken"] = self.norm().spoken(txt)
        elif c == 1:
            s["spoken"] = txt
            s["edited"] = True
        elif c == 2:
            ids = {x["id"] for x in self.p.data.get("sources", [])}
            s["sources"] = [x.strip().upper() for x in txt.replace(";", ",").split(",") if x.strip().upper() in ids]
        else:
            s["keywords"] = [x.strip() for x in txt.split(",") if x.strip()]
        self.state.touch("script")
        self.fill_table(sc)

    def norm(self):
        cfg = self.state.cfg
        return normalize.Normalizer(cfg.get("user_dict") or {},
                                    "ngàn" if cfg["content"].get("number_style") == "ngan" else "nghìn")

    def respell(self):
        if self.cur < 0:
            return
        self.p.snapshot()
        n = self.norm()
        for s in self.p.scenes[self.cur]["say"]:
            s["spoken"] = n.spoken(s["display"])
            s["edited"] = False
        self.state.touch("script")
        self.fill_table(self.p.scenes[self.cur])

    def prop_changed(self):
        if self._loading:
            return
        self.prop_template()

    def prop_template(self):
        k = self.prop.currentData()
        try:
            d = json.loads(self.prop_json.toPlainText() or "{}")
        except Exception:  # noqa: BLE001
            d = {}
        d["main"] = copy.deepcopy(S.PROP_TEMPLATES.get(k, {"type": k}))
        d.setdefault("extras", [])
        self.prop_json.setPlainText(json.dumps(d, ensure_ascii=False, indent=1))

    # ------------------------------------------------------------ cảnh
    def _ensure_script(self):
        if not self.p.data.get("script"):
            self.p.data["script"] = {"title": self.p.title, "hook": "", "warning": "", "cta": "", "scenes": []}

    def renumber(self):
        for i, sc in enumerate(self.p.scenes):
            sc["id"] = sc.get("id") or f"c{i + 1:02d}"

    def add_scene(self):
        self._ensure_script()
        self.p.snapshot()
        i = self.cur + 1 if self.cur >= 0 else len(self.p.scenes)
        used = {s.get("id") for s in self.p.scenes}
        k = len(self.p.scenes) + 1
        while f"c{k:02d}" in used:
            k += 1
        self.p.scenes.insert(i, {"id": f"c{k:02d}", "title": "Cảnh mới", "style": "desk",
                                 "tone": self.p.data.get("tone", "night_lamp"), "camera": "push", "frame": "group",
                                 "transition": "fly", "hit": False, "say": [new_sentence("Lời mới.")],
                                 "main": copy.deepcopy(S.PROP_TEMPLATES["note"]), "extras": [], "sfx": []})
        self.cur = i
        self.state.touch("script")
        self.reload()

    def dup_scene(self):
        if self.cur < 0:
            return
        self.p.snapshot()
        sc = copy.deepcopy(self.p.scenes[self.cur])
        used = {s.get("id") for s in self.p.scenes}
        k = len(self.p.scenes) + 1
        while f"c{k:02d}" in used:
            k += 1
        sc["id"] = f"c{k:02d}"
        self.p.scenes.insert(self.cur + 1, sc)
        self.cur += 1
        self.state.touch("script")
        self.reload()

    def del_scene(self):
        if self.cur < 0 or not ask(self, "Xoá cảnh", "Xoá cảnh này?"):
            return
        self.p.snapshot()
        del self.p.scenes[self.cur]
        self.cur = min(self.cur, len(self.p.scenes) - 1)
        self.state.touch("script")
        self.reload()

    def moved(self, *_):
        order = []
        for i in range(self.list.count()):
            t = self.list.item(i).text()
            order.append(int(t[:2]) - 1)
        self.p.snapshot()
        sc = self.p.scenes
        self.p.data["script"]["scenes"] = [sc[k] for k in order]
        self.cur = self.list.currentRow()
        self.state.touch("script")
        QTimer.singleShot(0, self.reload)

    def add_sentence(self):
        if self.cur < 0:
            return
        self.p.snapshot()
        self.p.scenes[self.cur]["say"].append(new_sentence("Câu mới."))
        self.state.touch("script")
        self.fill_table(self.p.scenes[self.cur])

    def del_sentence(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        if self.cur < 0 or not rows:
            return
        self.p.snapshot()
        for r in rows:
            del self.p.scenes[self.cur]["say"][r]
        self.state.touch("script")
        self.fill_table(self.p.scenes[self.cur])

    def undo(self):
        if self.p and self.p.undo():
            self.state.touch("script")
            self.reload()

    def redo(self):
        if self.p and self.p.redo():
            self.state.touch("script")
            self.reload()

    # ------------------------------------------------------------ AI
    def write(self):
        if not self.p.data.get("sources"):
            info(self, "Chưa có nguồn", "Anh làm bước Chủ đề và nguồn trước, để kịch bản có nguồn dẫn.")
            return
        if self.p.scenes and not ask(self, "Viết lại", "Viết lại toàn bộ kịch bản? Bản cũ vẫn hoàn tác được."):
            return
        self.run("script", lambda st: st.script(), "Viết kịch bản")

    def rewrite(self):
        if self.cur < 0:
            return
        note, ok = QInputDialog.getText(self, "Viết lại cảnh", "Anh muốn sửa gì? (vd: ngắn hơn, thêm số liệu, "
                                                               "đổi sang bảng so sánh)")
        if not ok:
            return
        idx = self.cur
        self.run("rewrite", lambda st: st.rewrite_scene(idx, note), "Viết lại cảnh")
