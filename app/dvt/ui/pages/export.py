"""Dựng bản đẹp và xuất: khung hình, chất lượng, nhạc, kiểm tra trước khi xuất, chữ đăng YouTube, gói CapCut."""
from __future__ import annotations

import os
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QPlainTextEdit, QSizePolicy, QSlider, QSplitter, QVBoxLayout, QWidget)

from ... import qa
from ...story import styles as S
from ..base import Page, button, info, label
from ..common import open_path
from ..widgets import Card, ChipGroup, field, scroll_page

LEVEL = {"error": ("Lỗi", "#ff5d6c"), "warn": ("Nên xem", "#f2b84b"), "info": ("Ghi chú", "#8d8c87")}


class ExportPage(Page):
    def __init__(self, state):
        super().__init__(state, "Bước 6", "Dựng và xuất",
                         "Dựng bản đẹp chạy song song nhiều nhân máy. Xong sẽ có video, phụ đề .srt, ảnh bìa, "
                         "chữ đăng YouTube và danh sách nguồn trong cùng một thư mục.")
        self.go = button("Dựng bản đẹp", "Primary", self.render)
        self.actions.addWidget(self.go)
        self.actions.addWidget(button("Gói CapCut", "", self.capcut,
                                      "Xuất giọng, nhạc, ảnh, phụ đề và từng cảnh để chỉnh tiếp trong CapCut"))
        self.actions.addWidget(button("Mở thư mục", "Gold", self.open_dir))

        split = QSplitter(Qt.Horizontal)
        self.lay.addWidget(split, 1)
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        c = Card("Thiết lập bản đẹp")
        self.ratios = ChipGroup([("16x9", "Ngang 16:9"), ("9x16", "Dọc 9:16")], exclusive=False)
        c.lay.addWidget(field("Khung hình", self.ratios))
        self.quality = ChipGroup([("1080", "1080p (đẹp)"), ("720", "720p (nhanh gấp đôi)")])
        c.lay.addWidget(field("Chất lượng", self.quality))
        self.shorts = QCheckBox("Cắt thêm một Shorts 60 giây hay nhất")
        c.lay.addWidget(self.shorts)
        self.subs = QCheckBox("In phụ đề lên hình")
        c.lay.addWidget(self.subs)
        row = QHBoxLayout()
        self.mood = QComboBox()
        for k in S.MUSIC_ORDER:
            self.mood.addItem(S.MUSIC_MOODS[k], k)
        row.addWidget(field("Nhạc nền", self.mood), 2)
        self.vol = QSlider(Qt.Horizontal)
        self.vol.setRange(0, 100)
        row.addWidget(field("Độ to nhạc", self.vol), 2)
        c.lay.addLayout(row)
        self.music_file = label("Nhạc có sẵn trong tool", "Muted", True)
        c.lay.addWidget(self.music_file)
        mrow = QHBoxLayout()
        mrow.addWidget(button("Chọn tệp nhạc riêng", "", self.pick_music))
        mrow.addWidget(button("Dùng nhạc có sẵn", "", self.builtin_music))
        mrow.addStretch(1)
        c.lay.addLayout(mrow)
        self.sfx = QCheckBox("Tiếng động (lật giấy, máy ảnh, nhịp tim)")
        c.lay.addWidget(self.sfx)
        c.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        lv.addWidget(c)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumHeight(140)
        self.preview.setStyleSheet("background: #000; border-radius: 8px; color: #8d8c87;")
        self.preview.setText("Hình đang dựng sẽ hiện ở đây")
        lv.addWidget(self.preview, 1)
        self.eta = label("", "Muted")
        lv.addWidget(self.eta)
        split.addWidget(scroll_page(left))

        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        qc = Card("Kiểm tra trước khi xuất")
        qrow = QHBoxLayout()
        self.qa_sum = label("", "Muted", True)
        qrow.addWidget(self.qa_sum, 1)
        qrow.addWidget(button("Kiểm lại", "", self.check))
        qc.lay.addLayout(qrow)
        self.qa_list = QListWidget()
        self.qa_list.setWordWrap(True)
        self.qa_list.itemDoubleClicked.connect(self.goto_issue)
        self.qa_list.setToolTip("Bấm đúp để tới cảnh cần sửa")
        self.qa_list.setMinimumHeight(90)
        qc.lay.addWidget(self.qa_list, 1)
        rv.addWidget(qc, 3)
        yc = Card("Chữ đăng YouTube")
        yrow = QHBoxLayout()
        yrow.addWidget(button("AI viết tiêu đề, mô tả, thẻ", "", self.youtube), 0)
        yrow.addStretch(1)
        yc.lay.addLayout(yrow)
        self.yt = QPlainTextEdit()
        self.yt.setPlaceholderText("Bấm nút trên để AI viết 3 tiêu đề, mô tả và thẻ. Mục lục và nguồn tự thêm khi xuất.")
        self.yt.setMinimumHeight(90)
        yc.lay.addWidget(self.yt, 1)
        rv.addWidget(yc, 2)
        oc = Card("Đã xuất")
        self.outs = QListWidget()
        self.outs.itemDoubleClicked.connect(lambda it: open_path(it.data(Qt.UserRole)))
        self.outs.setMinimumHeight(80)
        oc.lay.addWidget(self.outs)
        rv.addWidget(oc, 2)
        split.addWidget(right)
        split.setSizes([560, 520])

        for w in (self.ratios, self.quality):
            w.changed.connect(self.save)
        for w in (self.shorts, self.subs, self.sfx):
            w.toggled.connect(self.save)
        self.mood.activated.connect(self.save)
        self.vol.sliderReleased.connect(self.save)
        self.yt.textChanged.connect(self._yt_dirty)
        self._loading = False
        self.timer = QTimer(self)
        self.timer.setInterval(800)
        self.timer.timeout.connect(self.live)
        self.t0 = 0.0
        r = state.runner
        r.started.connect(self._started)
        r.finished.connect(self._done)
        r.failed.connect(lambda *_: self.timer.stop())
        r.stopped.connect(lambda *_: self.timer.stop())
        r.eta.connect(self._eta)

    # ------------------------------------------------------------ nạp / lưu
    def reload(self):
        self._loading = True
        d, v = self.p.data, self.state.cfg["video"]
        self.ratios.set_value(d.get("ratios") or v.get("ratios") or ["16x9"])
        self.quality.set_value(str(d.get("quality") or v.get("quality", "1080")))
        self.shorts.setChecked(bool(d.get("shorts", v.get("shorts", False))))
        self.subs.setChecked(bool(d.get("subtitles", v.get("subtitles", True))))
        self.sfx.setChecked(bool(v.get("sfx", True)))
        mood = d.get("music_mood") or v.get("music_mood")
        if not mood:
            from ...pipeline import default_mood
            mood = default_mood(self.p)
        self.mood.setCurrentIndex(max(0, self.mood.findData(mood)))
        self.vol.setValue(int(100 * float(d.get("music_volume", v.get("music_volume", 0.5)))))
        m = v.get("music", "builtin")
        self.music_file.setText(os.path.basename(m) if m not in ("builtin", "none") else "Nhạc có sẵn trong tool")
        self.yt.setPlainText(self.yt_text())
        self._loading = False
        self.check()
        self.list_outputs()

    def save(self, *_):
        if self._loading or not self.p:
            return
        d = self.p.data
        rs = self.ratios.value() or ["16x9"]
        d["ratios"] = rs if isinstance(rs, list) else [rs]
        d["quality"] = self.quality.value() or "1080"
        d["shorts"] = self.shorts.isChecked()
        d["subtitles"] = self.subs.isChecked()
        d["music_mood"] = self.mood.currentData()
        d["music_volume"] = self.vol.value() / 100
        self.state.cfg["video"]["sfx"] = self.sfx.isChecked()
        self.state.save_cfg()
        self.p.save()

    def pick_music(self):
        f, _ = QFileDialog.getOpenFileName(self, "Chọn nhạc nền", "", "Âm thanh (*.mp3 *.wav *.m4a *.ogg *.flac)")
        if f:
            self.state.cfg["video"]["music"] = f
            self.state.save_cfg()
            self.music_file.setText(os.path.basename(f))

    def builtin_music(self):
        self.state.cfg["video"]["music"] = "builtin"
        self.state.save_cfg()
        self.music_file.setText("Nhạc có sẵn trong tool")

    def yt_text(self) -> str:
        yt = self.p.data.get("youtube") or {}
        if not yt:
            return ""
        out = ["TIÊU ĐỀ:"] + list(yt.get("titles") or []) + ["", "MÔ TẢ:", yt.get("description", ""), "",
                                                             "THẺ:", ", ".join(yt.get("tags") or [])]
        if yt.get("thumb_text"):
            out += ["", "CHỮ ẢNH BÌA:", " / ".join(yt["thumb_text"])]
        return "\n".join(out)

    def _yt_dirty(self):
        if self._loading or not self.p:
            return
        text = self.yt.toPlainText()
        yt = self.p.data.setdefault("youtube", {})
        sec, buf = None, {}
        for line in text.splitlines():
            head = line.strip().rstrip(":").upper()
            if head in ("TIÊU ĐỀ", "MÔ TẢ", "THẺ", "CHỮ ẢNH BÌA"):
                sec = head
                buf[sec] = []
            elif sec:
                buf[sec].append(line)
        if "TIÊU ĐỀ" in buf:
            yt["titles"] = [x.strip("- ").strip() for x in buf["TIÊU ĐỀ"] if x.strip()]
        if "MÔ TẢ" in buf:
            yt["description"] = "\n".join(buf["MÔ TẢ"]).strip()
        if "THẺ" in buf:
            yt["tags"] = [t.strip() for t in " ".join(buf["THẺ"]).split(",") if t.strip()]
        if "CHỮ ẢNH BÌA" in buf:
            yt["thumb_text"] = [t.strip() for t in " ".join(buf["CHỮ ẢNH BÌA"]).split("/") if t.strip()]
        self.p.save()

    # ------------------------------------------------------------ kiểm tra
    def check(self):
        self.qa_list.clear()
        if not self.p:
            return
        try:
            items = qa.check(self.p, self.state.cfg)
        except Exception as e:  # noqa: BLE001
            self.qa_sum.setText(f"Không kiểm được: {e}")
            return
        self.qa_sum.setText(qa.summary(items))
        for x in items:
            name, col = LEVEL[x["level"]]
            where = f"Cảnh {x['scene'] + 1}: " if x.get("scene") is not None else ""
            text = f"{name} · {where}{x['text']}" + (f"\n→ {x['fix']}" if x.get("fix") else "")
            it = QListWidgetItem(text)
            it.setForeground(QColor(col))
            it.setData(Qt.UserRole, x)
            self.qa_list.addItem(it)

    def goto_issue(self, it):
        x = it.data(Qt.UserRole)
        if x and x.get("scene") is not None:
            page = "voice" if x.get("kind") == "voice" else "script"
            self.state.goto.emit(page, {"scene": x["scene"], "k": x.get("k")})

    def list_outputs(self):
        self.outs.clear()
        names = {"video_16x9": "Video 16:9", "video_9x16": "Video 9:16", "shorts": "Shorts", "srt": "Phụ đề .srt",
                 "thumb": "Ảnh bìa", "youtube": "Chữ đăng YouTube", "sources": "Danh sách nguồn",
                 "capcut": "Gói CapCut", "draft": "Bản nháp"}
        for k, v in (self.p.data.get("outputs") or {}).items():
            if isinstance(v, str) and v and os.path.exists(v):
                it = QListWidgetItem(f"{names.get(k, k)} — {os.path.basename(v)}")
                it.setData(Qt.UserRole, v)
                it.setToolTip(v)
                self.outs.addItem(it)

    # ------------------------------------------------------------ chạy
    def render(self):
        if not self.p.data["voice"].get("timeline"):
            info(self, "Chưa có giọng", "Anh làm bước Giọng đọc trước.")
            return
        errs = [x for x in qa.check(self.p, self.state.cfg) if x["level"] == "error"]
        if errs:
            from ..base import ask
            if not ask(self, "Còn lỗi", f"Còn {len(errs)} lỗi trong danh sách kiểm tra. Vẫn dựng bản đẹp?"):
                return
        self.save()
        self.run("render", lambda st: st.render(), "Dựng bản đẹp")

    def capcut(self):
        if not any(k.startswith("video_") for k in (self.p.data.get("outputs") or {})):
            info(self, "Chưa có bản đẹp", "Gói CapCut cắt từ video bản đẹp. Anh dựng bản đẹp trước.")
            return
        self.run("capcut", lambda st: st.capcut(), "Xuất gói CapCut")

    def youtube(self):
        self.run("youtube", lambda st: st.youtube(), "AI viết chữ đăng YouTube")

    def open_dir(self):
        from ...pipeline import Steps
        try:
            open_path(Steps(self.p, self.state.cfg, None).out_dir())
        except Exception:  # noqa: BLE001
            open_path(self.p.folder)

    def _started(self, name):
        if name == "Dựng bản đẹp":
            self.t0 = time.time()
            self.timer.start()

    def live(self):
        if not self.p or not self.isVisible():
            return
        p = os.path.join(self.p.folder, "work", "live.jpg")
        if os.path.exists(p):
            pm = QPixmap(p)
            if not pm.isNull():
                self.preview.setPixmap(pm.scaled(self.preview.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def _eta(self, sec):
        if self.timer.isActive():
            m, s = divmod(int(max(0, sec)), 60)
            self.eta.setText(f"Còn khoảng {m} phút {s:02d} giây")

    def _done(self, name, res):
        self.timer.stop()
        if not self.p:
            return
        if name == "youtube":
            self._loading = True
            self.yt.setPlainText(self.yt_text())
            self._loading = False
        if name == "render":
            took = time.time() - self.t0
            self.eta.setText(f"Xong sau {int(took // 60)} phút {int(took % 60)} giây")
            self.live()
        self.list_outputs()
        self.check()
