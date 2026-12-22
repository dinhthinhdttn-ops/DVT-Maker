"""Chủ đề và nguồn: ý tưởng, link, file Word/PDF, ghi chú; AI tìm báo chính thống, đọc, tóm tắt."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QHeaderView,
                               QLineEdit, QListWidget, QPlainTextEdit, QSpinBox, QSplitter, QTableWidget,
                               QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget)

from ...story import styles as S
from ..base import Page, button, info, label
from ..widgets import Card, ChipGroup, field, scroll_page


class TopicPage(Page):
    def __init__(self, state):
        super().__init__(state, "Bước 1", "Chủ đề và nguồn",
                         "Đưa ý tưởng, link bài báo hoặc file. AI chỉ lấy tin từ báo chính thống và ghi rõ nguồn.")
        self.go = button("Tìm và đọc nguồn", "Primary", self.research)
        self.actions.addWidget(self.go)
        self.next = button("Sang viết kịch bản  →", "Gold", lambda: self.state.goto.emit("script", {}))
        self.actions.addWidget(self.next)
        split = QSplitter(Qt.Horizontal)
        self.lay.addWidget(split, 1)

        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 8, 0)
        c = Card("Ý tưởng")
        self.title = QLineEdit()
        c.lay.addWidget(field("Tên video", self.title))
        self.topic = QPlainTextEdit()
        self.topic.setFixedHeight(80)
        c.lay.addWidget(field("Chủ đề", self.topic))
        self.mode = ChipGroup([("case", "Vụ án"), ("analysis", "Phân tích")])
        c.lay.addWidget(field("Kiểu", self.mode))
        row = QHBoxLayout()
        self.minutes = QSpinBox()
        self.minutes.setRange(3, 10)
        self.minutes.setSuffix(" phút")
        row.addWidget(field("Độ dài", self.minutes))
        self.tone = QComboBox()
        for k in S.TONE_ORDER:
            self.tone.addItem(S.label("tone", k), k)
        row.addWidget(field("Tông màu", self.tone))
        c.lay.addLayout(row)
        row = QHBoxLayout()
        self.tpl = QComboBox()
        for cb in (self.tpl, self.tone):     # tên mẫu dài không được đẩy rộng cột trái
            cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            cb.setMinimumContentsLength(10)
        S.register_custom_mixes(state.cfg)
        self.fill_mixes()
        trow = QWidget()
        tv = QVBoxLayout(trow)
        tv.setContentsMargins(0, 0, 0, 0)
        tv.addWidget(self.tpl)
        th = QHBoxLayout()
        self.prev_btn = button("▶ Xem thử", "", lambda: self._preview(), "Xem video mẫu của mẫu phối này")
        th.addWidget(self.prev_btn)
        th.addWidget(button("＋ Phối mẫu mới", "", self.new_mix, "Tự phối mẫu mới từ các kiểu dựng và lưu lại"))
        th.addStretch(1)
        tv.addLayout(th)
        row.addWidget(field("Mẫu phối cảnh", trow), 1)
        c.lay.addLayout(row)
        lv.addWidget(c)
        c2 = Card("Link, file và ghi chú", "Link bài báo: mỗi dòng một link.\nFile: Word, PDF có chữ, TXT.\n"
                                           "Ghi chú: điều anh muốn nhấn mạnh hoặc tránh.")
        self.links = QPlainTextEdit()
        self.links.setPlaceholderText("https://…")
        self.links.setFixedHeight(90)
        c2.lay.addWidget(self.links)
        fr = QHBoxLayout()
        self.files = QListWidget()
        self.files.setFixedHeight(70)
        fr.addWidget(self.files, 1)
        fb = QVBoxLayout()
        fb.addWidget(button("Thêm file", "", self.add_file))
        fb.addWidget(button("Bỏ file", "", self.del_file))
        fr.addLayout(fb)
        c2.lay.addLayout(fr)
        self.notes = QPlainTextEdit()
        self.notes.setPlaceholderText("Ghi chú cho AI (không bắt buộc)")
        self.notes.setFixedHeight(64)
        c2.lay.addWidget(self.notes)
        self.search = QCheckBox("Cho AI tự tìm thêm báo chính thống bằng Google")
        c2.lay.addWidget(self.search)
        lv.addWidget(c2)
        lv.addStretch(1)
        split.addWidget(scroll_page(left))

        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(8, 0, 0, 0)
        rv.addWidget(label("Nguồn đã đọc", "H2"))
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Mã", "Báo / file", "Tiêu đề", "Ngày đăng", "Dùng", "Link"])
        self.table.setToolTip("Bấm đúp một dòng để mở bài báo, đối chiếu với kịch bản")
        self.table.cellDoubleClicked.connect(self._open_source)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.cellChanged.connect(self._toggle_used)
        rv.addWidget(self.table, 2)
        br = QHBoxLayout()
        br.addWidget(button("Bỏ nguồn đã chọn", "Danger", self.remove_source))
        br.addStretch(1)
        self.count = label("", "Muted")
        br.addWidget(self.count)
        rv.addLayout(br)
        rv.addWidget(label("Tóm tắt của AI", "H2"))
        self.summary = QTextBrowser()
        self.summary.setOpenExternalLinks(False)
        rv.addWidget(self.summary, 3)
        split.addWidget(right)
        split.setSizes([480, 640])
        for w in (self.title, ):
            w.editingFinished.connect(self.save)
        state.runner.finished.connect(lambda n, r: self.reload() if n == "research" else None)
        state.runner.event.connect(self._writing)
        state.runner.log.connect(self._log_line)

    def _log_line(self, m: str):
        """Khi đang tìm nguồn, hiện từng bài đang đọc ngay trong ô tóm tắt."""
        if self.state.runner.name == "research" and not m.startswith("LỖI"):
            self.summary.append(f"<span style='color:#9b9a95'>{m}</span>")

    def _writing(self, kind, d):
        if kind != "writing" or d.get("stage") != "research":
            return
        from ..common import readable_partial
        import html as _h
        txt = readable_partial(d.get("text", ""), 40)
        self.summary.setHtml("<p style='color:#f2b84b'><b>Gemini đang tóm tắt…</b></p><pre style='white-space:pre-wrap'>"
                             + _h.escape(txt) + " ▌</pre>")

    # ------------------------------------------------------------
    def reload(self):
        d = self.p.data
        self.title.setText(d.get("title", ""))
        self.topic.setPlainText(d.get("topic", ""))
        self.mode.set_value(d.get("mode", "case"))
        self.minutes.setValue(int(d.get("minutes", 5)))
        self.tpl.setCurrentIndex(max(0, self.tpl.findData(d.get("template", ""))))
        self.tone.setCurrentIndex(max(0, self.tone.findData(d.get("tone", "night_lamp"))))
        self.links.setPlainText("\n".join(d["inputs"].get("links", [])))
        self.files.clear()
        for f in d["inputs"].get("files", []):
            self.files.addItem(f)
        self.notes.setPlainText(d["inputs"].get("notes", ""))
        self.search.setChecked(bool(d.get("search", self.state.cfg["gemini"].get("search", True))))
        self.fill_sources()
        self.fill_summary()

    def fill_sources(self):
        self.table.blockSignals(True)
        src = self.p.data.get("sources", [])
        self.table.setRowCount(len(src))
        for r, s in enumerate(src):
            self.table.setItem(r, 0, QTableWidgetItem(s["id"]))
            self.table.setItem(r, 1, QTableWidgetItem(s.get("outlet") or s.get("kind", "")))
            self.table.setItem(r, 2, QTableWidgetItem(s.get("title", "")))
            self.table.setItem(r, 3, QTableWidgetItem(s.get("date", "")))
            it = QTableWidgetItem()
            it.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            it.setCheckState(Qt.Checked if s.get("used", True) else Qt.Unchecked)
            self.table.setItem(r, 4, it)
            self.table.setItem(r, 5, QTableWidgetItem(s.get("url", "")))
        self.table.resizeColumnsToContents()
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        hh.setSectionResizeMode(5, QHeaderView.Interactive)
        self.table.setColumnWidth(5, min(self.table.columnWidth(5), 170))
        self.table.blockSignals(False)
        n = sum(1 for s in src if s.get("used", True))
        self.count.setText(f"{n}/{len(src)} nguồn được dùng")

    def fill_summary(self):
        sm = self.p.data.get("summary") or {}
        if not sm:
            rep = self.p.data.get("report") or []
            self.summary.setHtml("<p style='color:#9b9a95'>Chưa có. Bấm <b>Tìm và đọc nguồn</b>.</p>" +
                                 "".join(f"<p style='color:#f2b84b'>{e}</p>" for e in rep))
            return
        h = []
        if sm.get("status"):
            h.append(f"<p><b style='color:#f2b84b'>Trạng thái:</b> {sm['status']}</p>")
        if sm.get("angle"):
            h.append(f"<p><b style='color:#f2b84b'>Góc kể gợi ý:</b> {sm['angle']}</p>")
        if sm.get("milestones"):
            h.append("<p><b>Mốc chính</b></p><ul>" + "".join(
                f"<li><b>{m.get('date', '')}</b> {m.get('event', '')} <span style='color:#9b9a95'>"
                f"[{', '.join(m.get('sources') or [])}]</span></li>" for m in sm["milestones"]) + "</ul>")
        if sm.get("numbers"):
            h.append("<p><b>Con số</b></p><ul>" + "".join(
                f"<li><b>{m.get('value', '')}</b>: {m.get('meaning', '')} <span style='color:#9b9a95'>"
                f"[{', '.join(m.get('sources') or [])}]</span></li>" for m in sm["numbers"]) + "</ul>")
        if sm.get("people"):
            h.append("<p><b>Nhân vật</b></p><ul>" + "".join(
                f"<li>{m.get('name', '')}: {m.get('role', '')}</li>" for m in sm["people"]) + "</ul>")
        if sm.get("conflicts"):
            h.append("<p><b style='color:#ff4d5e'>Nguồn nói khác nhau</b></p><ul>" +
                     "".join(f"<li>{c}</li>" for c in sm["conflicts"]) + "</ul>")
        for e in self.p.data.get("report") or []:
            h.append(f"<p style='color:#f2b84b'>{e}</p>")
        self.summary.setHtml("".join(h))

    def save(self):
        if not self.p:
            return
        d = self.p.data
        d["title"] = self.title.text().strip() or d.get("title", "")
        d["topic"] = self.topic.toPlainText().strip()
        d["mode"] = self.mode.value() or "case"
        d["minutes"] = self.minutes.value()
        d["template"] = self.tpl.currentData()
        d["tone"] = self.tone.currentData()
        d["inputs"]["links"] = [x.strip() for x in self.links.toPlainText().splitlines() if x.strip()]
        d["inputs"]["files"] = [self.files.item(i).text() for i in range(self.files.count())]
        d["inputs"]["notes"] = self.notes.toPlainText().strip()
        d["search"] = self.search.isChecked()
        self.p.save()

    def hideEvent(self, e):
        self.save()
        super().hideEvent(e)

    def add_file(self):
        fs, _ = QFileDialog.getOpenFileNames(self, "Chọn file", "", "Văn bản (*.docx *.pdf *.txt *.md)")
        for f in fs:
            self.files.addItem(f)
        self.save()

    def del_file(self):
        for it in self.files.selectedItems():
            self.files.takeItem(self.files.row(it))
        self.save()

    def _preview(self):
        from ..common import show_mix_preview
        show_mix_preview(self, self.tpl.currentData() or "", self.prev_btn)

    def fill_mixes(self):
        cur = self.tpl.currentData()
        self.tpl.clear()
        self.tpl.addItem("Theo kiểu video", "")
        for k in S.MIX_ORDER:
            m = S.MIXES[k]
            self.tpl.addItem(("★ " if m.get("custom") else "") + m["label"] + "  ("
                             + ", ".join(S.SCENE_STYLES[x]["label"] for x in m["styles"]) + ")", k)
        if cur is not None:
            self.tpl.setCurrentIndex(max(0, self.tpl.findData(cur)))

    def new_mix(self):
        from PySide6.QtWidgets import QDialog, QDialogButtonBox
        d = QDialog(self)
        d.setWindowTitle("Phối mẫu mới")
        v = QVBoxLayout(d)
        name = QLineEdit()
        name.setPlaceholderText("Vd: Vụ án kinh tế")
        v.addWidget(field("Tên mẫu", name))
        v.addWidget(label("Chọn 2–3 kiểu dựng. Tool chia cảnh cho các kiểu này theo nội dung.", "Muted", True))
        boxes = {}
        for k in S.STYLE_ORDER:
            cb = QCheckBox(f"{S.SCENE_STYLES[k]['label']} – {S.SCENE_STYLES[k]['hint']}")
            boxes[k] = cb
            v.addWidget(cb)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        v.addWidget(bb)
        if not d.exec():
            return
        styles = [k for k, cb in boxes.items() if cb.isChecked()]
        lab = name.text().strip()
        if not lab or not styles:
            info(self, "Chưa đủ", "Anh đặt tên mẫu và chọn ít nhất một kiểu dựng.")
            return
        key = S.mix_key_for(lab)
        self.state.cfg.setdefault("custom_mixes", {})[key] = {"label": lab, "styles": styles}
        self.state.save_cfg()
        S.register_custom_mixes(self.state.cfg)
        self.fill_mixes()
        self.tpl.setCurrentIndex(max(0, self.tpl.findData(key)))
        self.save()

    def _open_source(self, r, _c=0):
        src = self.p.data.get("sources", [])
        if 0 <= r < len(src) and src[r].get("url"):
            from ..common import open_url
            open_url(src[r]["url"])

    def _toggle_used(self, r, c):
        if c != 4:
            return
        src = self.p.data["sources"][r]
        src["used"] = self.table.item(r, 4).checkState() == Qt.Checked
        self.p.save()
        self.fill_sources()

    def remove_source(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        for r in rows:
            del self.p.data["sources"][r]
        self.state.touch("sources")
        self.fill_sources()

    def research(self):
        self.save()
        if not (self.p.data.get("topic") or self.p.data["inputs"]["links"] or self.p.data["inputs"]["files"]):
            info(self, "Thiếu chủ đề", "Anh ghi chủ đề hoặc thêm link, file trước.")
            return
        if self.run("research", lambda st: st.research(), "Tìm và đọc nguồn"):
            self.summary.setHtml("<p style='color:#f2b84b'><b>Đang tìm và đọc nguồn…</b></p>")


_ = os
