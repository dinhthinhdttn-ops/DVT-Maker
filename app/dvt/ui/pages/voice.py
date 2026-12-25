"""Giọng đọc: VieNeu đọc từng câu (giọng có sẵn hoặc giọng anh nhân bản), hoặc nhập tệp giọng thật."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDoubleSpinBox, QFileDialog, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout)

from ... import paths
from ...engines import models as M
from ...text import normalize
from ..base import Page, button, info, label
from ..common import my_voices, to_wav48, voice_options
from ..player import Player
from ..widgets import Card, ChipGroup, field


class VoicePage(Page):
    def __init__(self, state):
        super().__init__(state, "Bước 3", "Giọng đọc",
                         "VieNeu đọc từng câu theo cột Lời đọc. Câu nào sửa thì chỉ đọc lại câu đó. "
                         "Whisper nghe lại và tô đỏ câu nghe khác lời.")
        self.go = button("Đọc giọng", "Primary", self.read)
        self.actions.addWidget(self.go)
        self.next_btn = button("Sang ảnh  →", "Gold", lambda: self.state.goto.emit(
            "media" if self.p and self.p.engine == "media" else "images", {}))
        self.actions.addWidget(self.next_btn)
        c = Card("Cách làm giọng")
        row = QHBoxLayout()
        self.mode = ChipGroup([("tts", "Máy đọc (VieNeu)"), ("import", "Giọng thật của anh (tệp mp3/wav)")])
        self.mode.changed.connect(self.mode_changed)
        row.addWidget(field("Nguồn giọng", self.mode), 2)
        self.voice = QComboBox()
        row.addWidget(field("Giọng", self.voice), 2)
        row.addWidget(button("＋ Giọng của anh", "", self.add_voice, "Nhân bản giọng từ 5–15 giây ghi âm sạch"))
        self.speed = QDoubleSpinBox()
        self.speed.setRange(0.8, 1.25)
        self.speed.setSingleStep(0.05)
        self.speed.setSuffix(" ×")
        row.addWidget(field("Tốc độ", self.speed))
        c.lay.addLayout(row)
        row = QHBoxLayout()
        self.file_lbl = label("", "Muted")
        row.addWidget(self.file_lbl, 1)
        self.pick = button("Chọn tệp giọng…", "", self.pick_file)
        row.addWidget(self.pick)
        self.srt_btn = button("Giọng kèm phụ đề .srt…", "", self.pick_srt,
                              "Có sẵn tệp giọng và tệp phụ đề .srt khớp lời bình: tool khớp theo phụ đề, nhanh và đúng hơn")
        row.addWidget(self.srt_btn)
        c.lay.addLayout(row)
        self.state_lbl = label("", "Muted", True)
        c.lay.addWidget(self.state_lbl)
        self.lay.addWidget(c)

        head = QHBoxLayout()
        head.addWidget(label("Từng câu", "H2"))
        head.addStretch(1)
        self.sum = label("", "Muted")
        head.addWidget(self.sum)
        head.addWidget(button("▶ Nghe cả bài", "", self.play_all))
        head.addWidget(button("■", "", lambda: Player.get().stop()))
        head.addWidget(button("Đọc lại câu đã chọn", "Gold", self.reread))
        self.lay.addLayout(head)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Cảnh", "Lời đọc", "Bắt đầu", "Dài", "Whisper nghe"])
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(4, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setWordWrap(True)
        self.table.cellDoubleClicked.connect(self.play_row)
        self.lay.addWidget(self.table, 1)
        self.lay.addWidget(label("Bấm đúp một câu để nghe. Sửa lời ở trang Kịch bản rồi bấm Đọc giọng, chỉ câu sửa "
                                 "được đọc lại.", "Muted"))
        state.runner.finished.connect(lambda n, r: self.reload() if n in ("voice", "reread") else None)
        state.runner.event.connect(self._ev)

    def _ev(self, kind, d):
        if kind == "sentence" and self.isVisible():
            r = d.get("index", -1)
            if 0 <= r < self.table.rowCount():
                self.table.item(r, 3).setText("✓")

    def reload(self):
        t = self.state.cfg["tts"]
        self.voice.clear()
        for key, lb in voice_options():
            self.voice.addItem(lb, key)
        self.voice.setCurrentIndex(max(0, self.voice.findData(t.get("voice") or "")))
        self.speed.setValue(float(t.get("speed", 1.0)))
        v = self.p.data["voice"]
        self.mode.set_value(v.get("mode", "tts"))
        self.file_lbl.setText(v.get("file") or "Chưa chọn tệp")
        self.mode_changed()
        media = self.p.engine == "media"
        self.srt_btn.setVisible(media)
        self.next_btn.setText("Sang Ảnh và video  →" if media else "Sang ảnh  →")
        ok = M.is_installed("vieneu_turbo")
        wh = M.is_installed("whisper_small")
        self.state_lbl.setText(("VieNeu đã cài." if ok else "Lần đầu đọc giọng sẽ tự tải VieNeu (khoảng 650 MB).")
                               + (" Whisper đã cài." if wh else " Whisper sẽ tự tải khi cần (khoảng 470 MB)."))
        self.fill()

    def mode_changed(self):
        imp = self.mode.value() == "import"
        self.voice.setEnabled(not imp)
        self.speed.setEnabled(not imp)
        self.pick.setVisible(imp)
        self.file_lbl.setVisible(imp)
        self.go.setText("Khớp giọng với kịch bản" if imp else "Đọc giọng")

    def fill(self):
        sents = self.p.sentences()
        tl = self.p.data["voice"].get("timeline") or {}
        ts = tl.get("sentences") or []
        flags = {f["index"] for f in self.p.data["voice"].get("flags") or []}
        self.table.setRowCount(len(sents))
        for r, s in enumerate(sents):
            t = ts[r] if r < len(ts) else {}
            self.table.setItem(r, 0, QTableWidgetItem(str(s["scene"] + 1)))
            self.table.setItem(r, 1, QTableWidgetItem(s["spoken"]))
            self.table.setItem(r, 2, QTableWidgetItem(f"{t['start']:.1f}s" if t else ""))
            self.table.setItem(r, 3, QTableWidgetItem(f"{t['end'] - t['start']:.1f}s" if t else ""))
            heard = t.get("heard", "")
            it = QTableWidgetItem((f"{int(t.get('sim', 0) * 100)}%  " if heard else "") + heard)
            if r in flags:
                for c in range(5):
                    self.table.item(r, c).setBackground(QColor("#3a1a1f"))
            self.table.setItem(r, 4, it)
        self.table.resizeRowsToContents()
        if tl:
            self.sum.setText(f"{len(ts)} câu · {tl['duration'] / 60:.1f} phút · "
                             f"{len(flags)} câu cần nghe lại" if flags else
                             f"{len(ts)} câu · {tl['duration'] / 60:.1f} phút")
        else:
            self.sum.setText("Chưa có giọng")

    def save_opts(self):
        t = self.state.cfg["tts"]
        t["voice"] = self.voice.currentData() or ""
        t["speed"] = round(self.speed.value(), 2)
        self.state.save_cfg()
        self.p.data["voice"]["mode"] = self.mode.value() or "tts"
        self.p.save()

    def pick_file(self):
        f, _ = QFileDialog.getOpenFileName(self, "Tệp giọng", "", "Âm thanh (*.mp3 *.wav *.m4a *.ogg *.flac *.aac)")
        if f:
            self.p.data["voice"]["file"] = f
            self.p.save()
            self.file_lbl.setText(f)

    def pick_srt(self):
        if not self.p.scenes:
            info(self, "Chưa có lời bình", "Anh tách lời bình trước.")
            return
        a, _ = QFileDialog.getOpenFileName(self, "Tệp giọng", "", "Âm thanh (*.mp3 *.wav *.m4a *.ogg *.flac *.aac)")
        if not a:
            return
        s_, _ = QFileDialog.getOpenFileName(self, "Tệp phụ đề .srt của giọng này", os.path.dirname(a), "Phụ đề (*.srt)")
        if not s_:
            return
        self.run("voice", lambda st: st.import_srt(a, s_), "Khớp giọng theo phụ đề")

    def read(self):
        if not self.p.scenes:
            info(self, "Chưa có kịch bản", "Anh làm kịch bản trước.")
            return
        self.save_opts()
        if self.mode.value() == "import" and not self.p.data["voice"].get("file"):
            self.pick_file()
            if not self.p.data["voice"].get("file"):
                return
        self.run("voice", lambda st: st.voice(), "Đọc giọng")

    def reread(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        if not rows or self.mode.value() == "import":
            return
        self.save_opts()
        self.run("reread", lambda st: st.voice(only=rows), "Đọc lại câu")

    def play_row(self, r, _c=0):
        tl = self.p.data["voice"].get("timeline") or {}
        ts = tl.get("sentences") or []
        wav = os.path.join(self.p.sub("voice"), "voice.wav")
        if r < len(ts) and os.path.exists(wav):
            Player.get().play(wav, ts[r]["start"], ts[r]["end"] + 0.1)

    def play_all(self):
        wav = os.path.join(self.p.sub("voice"), "voice.wav")
        if os.path.exists(wav):
            Player.get().play(wav)

    def add_voice(self):
        f, _ = QFileDialog.getOpenFileName(self, "Ghi âm giọng (5–15 giây, sạch, không nhạc)", "",
                                           "Âm thanh (*.mp3 *.wav *.m4a *.ogg *.flac)")
        if not f:
            return
        name, ok = QInputDialog.getText(self, "Tên giọng", "Đặt tên cho giọng này:")
        if not ok or not name.strip():
            return
        d = os.path.join(paths.voices_dir(), name.strip())
        try:
            to_wav48(f, os.path.join(d, "sample.wav"))
        except Exception as e:  # noqa: BLE001
            info(self, "Không đọc được tệp", str(e))
            return
        self.state.cfg["tts"]["voice"] = "clone:" + name.strip()
        self.state.save_cfg()
        self.reload()


    def focus_args(self, args):
        """Chọn câu cần nghe lại (tới từ danh sách kiểm tra)."""
        if not self.p or args.get("scene") is None:
            return
        for r, s in enumerate(self.p.sentences()):
            if s["scene"] == args["scene"] and (args.get("k") is None or s["k"] == args["k"]):
                if r < self.table.rowCount():
                    self.table.selectRow(r)
                    self.table.scrollToItem(self.table.item(r, 0))
                break


_ = (Qt, QLabel, QVBoxLayout, normalize, my_voices)
