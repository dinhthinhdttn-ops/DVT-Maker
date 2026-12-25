"""Timeline kiểu CapCut: xem bản nháp, các rãnh cảnh / câu / giọng / nhạc / phụ đề, nhảy tới chỗ cần sửa."""
from __future__ import annotations

import os

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QFont, QKeySequence, QPainter, QPainterPath, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QMenu, QPlainTextEdit, QScrollArea, QSizePolicy,
                               QSlider, QSplitter, QStackedWidget, QVBoxLayout, QWidget)

from ...render.scene import scene_times
from ...story import styles as S
from ..base import Page, button, info, label

ROWS = [("Cảnh", 64), ("Câu", 34), ("Giọng", 46), ("Nhạc, tiếng động", 26), ("Phụ đề", 22)]
HEAD = 118
RULER = 22
COL = {"bg": QColor("#16171a"), "row": QColor("#1c1d21"), "row2": QColor("#202126"), "line": QColor("#2d3036"),
       "text": QColor("#ecebe7"), "muted": QColor("#8d8c87"), "red": QColor("#d7263d"), "gold": QColor("#f2b84b"),
       "blue": QColor("#5b8def"), "green": QColor("#3ccf7a")}


def fmt(t: float) -> str:
    m, s = divmod(max(0, t), 60)
    return f"{int(m)}:{s:04.1f}"


class Tracks(QWidget):
    seek = Signal(float)
    open_scene = Signal(int)
    scene_menu = Signal(int, object)
    scene_moved = Signal(int, int)          # cảnh i kéo tới vị trí j
    scene_resized = Signal(int, float)      # cảnh i kéo mép phải tới giây t

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.pps = 24.0          # điểm ảnh mỗi giây
        self.dur = 0.0
        self.pos = 0.0
        self.scenes = []         # (start, end, title, hit, style, thumb pixmap)
        self.voice_ends = []     # giây lời đọc của mỗi cảnh kết thúc (không kéo cảnh ngắn hơn lời)
        self.sents = []          # (start, end, text, flagged, keywords)
        self.wave = None
        self.marks = []          # (t, kind)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(RULER + sum(h for _, h in ROWS) + 4)
        self._hover = None
        self._drag = None        # {"mode": "move"|"resize", "i": cảnh, "x0": x lúc bấm, "x": x hiện tại}
        self.shorts = None       # (a, b) đoạn Shorts 60 giây, vẽ dải vàng trên thước

    def set_data(self, dur, scenes, sents, wave, marks, voice_ends=None):
        self.dur, self.scenes, self.sents, self.wave, self.marks = dur, scenes, sents, wave, marks
        self.voice_ends = voice_ends or [b for _a, b, *_r in scenes]
        self.relayout()

    def relayout(self):
        self.setFixedWidth(int(HEAD + max(10.0, self.dur) * self.pps + 40))
        self.update()

    def x_of(self, t):
        return HEAD + t * self.pps

    def t_of(self, x):
        return max(0.0, min(self.dur, (x - HEAD) / self.pps))

    def set_pos(self, t):
        self.pos = t
        self.update()

    def row_y(self, k):
        return RULER + sum(h for _, h in ROWS[:k])

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), COL["bg"])
        vis = e.rect()
        f = QFont(self.font())
        f.setPointSizeF(max(7.5, f.pointSizeF() - 1.5))
        p.setFont(f)
        # thước
        step = 1 if self.pps > 60 else 5 if self.pps > 14 else 10 if self.pps > 6 else 30
        p.setPen(COL["muted"])
        t = 0
        while t <= self.dur + step:
            x = self.x_of(t)
            if vis.left() - 50 <= x <= vis.right() + 50:
                p.drawLine(QPointF(x, RULER - 6), QPointF(x, RULER))
                p.drawText(QPointF(x + 3, RULER - 8), fmt(t)[:-2])
            t += step
        if self.shorts:
            sa, sb = self.shorts
            p.fillRect(QRectF(self.x_of(sa), 0, (sb - sa) * self.pps, RULER), QColor(242, 184, 75, 60))
            p.setPen(COL["gold"])
            p.drawText(QPointF(self.x_of(sa) + 4, 10), "SHORTS")
        for k, (name, h) in enumerate(ROWS):
            y = self.row_y(k)
            p.fillRect(QRectF(0, y, self.width(), h), COL["row"] if k % 2 == 0 else COL["row2"])
            p.setPen(COL["line"])
            p.drawLine(QPointF(0, y + h), QPointF(self.width(), y + h))
        # cảnh
        y0, h0 = self.row_y(0), ROWS[0][1]
        for i, (a, b, title, hit, style, pm) in enumerate(self.scenes):
            r = QRectF(self.x_of(a) + 1, y0 + 4, max(4, (b - a) * self.pps - 2), h0 - 8)
            if r.right() < vis.left() or r.left() > vis.right():
                continue
            path = QPainterPath()
            path.addRoundedRect(r, 6, 6)
            p.fillPath(path, QColor("#3a2a1c") if not hit else QColor("#4a1a22"))
            if pm is not None and r.width() > 30:
                p.save()
                p.setClipPath(path)
                tw = int(min(r.width(), pm.width() * (r.height() / max(1, pm.height()))))
                x = r.left()
                while x < r.right():
                    p.drawPixmap(QRectF(x, r.top(), tw, r.height()), pm, QRectF(0, 0, pm.width(), pm.height()))
                    x += tw * 3
                p.restore()
            p.setPen(QPen(COL["red"] if hit else COL["gold"], 1.4 if i == self._hover else 1))
            p.drawPath(path)
            p.setPen(COL["text"])
            p.fillRect(QRectF(r.left() + 3, r.top() + 3, min(r.width() - 6, 220), 15), QColor(0, 0, 0, 150))
            p.drawText(QRectF(r.left() + 6, r.top() + 2, r.width() - 10, 16), Qt.AlignLeft | Qt.AlignVCenter,
                       f"{i + 1}. {title}")
        # câu
        y1, h1 = self.row_y(1), ROWS[1][1]
        for a, b, text, bad, kw in self.sents:
            r = QRectF(self.x_of(a), y1 + 4, max(3, (b - a) * self.pps - 1), h1 - 8)
            if r.right() < vis.left() or r.left() > vis.right():
                continue
            p.fillRect(r, QColor("#5a1f28") if bad else QColor("#26324a"))
            p.setPen(COL["text"])
            p.drawText(r.adjusted(4, 0, -2, 0), Qt.AlignVCenter | Qt.AlignLeft, text)
        # sóng giọng
        y2, h2 = self.row_y(2), ROWS[2][1]
        if self.wave is not None and len(self.wave):
            n = len(self.wave)
            p.setPen(QPen(COL["green"], 1))
            mid = y2 + h2 / 2
            x0 = max(int(vis.left()), HEAD)
            x1 = min(int(vis.right()), int(self.x_of(self.dur)))
            for x in range(x0, x1, 2):
                k = int(self.t_of(x) / max(1e-6, self.dur) * (n - 1))
                a = float(self.wave[k]) * (h2 / 2 - 4)
                p.drawLine(QPointF(x, mid - a), QPointF(x, mid + a))
        # nhạc / tiếng động
        y3, h3 = self.row_y(3), ROWS[3][1]
        p.fillRect(QRectF(HEAD, y3 + 8, self.dur * self.pps, h3 - 16), QColor("#2d2440"))
        for t, kind in self.marks:
            x = self.x_of(t)
            col = COL["red"] if kind == "hit" else COL["gold"]
            p.setPen(QPen(col, 2))
            p.drawLine(QPointF(x, y3 + 3), QPointF(x, y3 + h3 - 3))
        # phụ đề: từ nhấn
        y4, h4 = self.row_y(4), ROWS[4][1]
        for a, b, text, bad, kw in self.sents:
            r = QRectF(self.x_of(a), y4 + 5, max(3, (b - a) * self.pps - 1), h4 - 10)
            p.fillRect(r, QColor("#2a2b30"))
            if kw:
                p.setPen(COL["gold"])
                p.drawText(r.adjusted(3, -3, 0, 3), Qt.AlignVCenter | Qt.AlignLeft, " · ".join(kw))
        # tên rãnh (cố định bên trái theo vùng nhìn)
        left = vis.left()
        p.fillRect(QRectF(left, RULER, HEAD - 6, self.height()), QColor("#121315"))
        p.setPen(COL["muted"])
        for k, (name, h) in enumerate(ROWS):
            p.drawText(QRectF(left + 10, self.row_y(k), HEAD - 16, h), Qt.AlignVCenter | Qt.AlignLeft, name)
        # đang kéo cảnh
        if self._drag and abs(self._drag["x"] - self._drag["x0"]) > 4:
            d = self._drag
            a, b = self.scenes[d["i"]][0], self.scenes[d["i"]][1]
            if d["mode"] == "resize":
                xe = max(self.x_of(d["min_end"]), d["x"])
                p.fillRect(QRectF(self.x_of(a), y0 + 4, xe - self.x_of(a), h0 - 8), QColor(242, 184, 75, 70))
                p.setPen(QPen(COL["gold"], 2))
                p.drawLine(QPointF(xe, y0), QPointF(xe, y0 + h0))
                p.drawText(QPointF(xe + 4, y0 + 14), f"{(xe - self.x_of(a)) / self.pps:.1f}s")
            else:
                j = self.drop_index(d["x"])
                xs = self.x_of(self.scenes[j][0]) if j < len(self.scenes) else self.x_of(self.scenes[-1][1])
                p.setPen(QPen(COL["gold"], 3))
                p.drawLine(QPointF(xs, y0), QPointF(xs, y0 + h0))
                p.fillRect(QRectF(d["x"] - 40, y0 + 10, 80, h0 - 20), QColor(242, 184, 75, 90))
        # đầu phát
        x = self.x_of(self.pos)
        p.setPen(QPen(COL["red"], 2))
        p.drawLine(QPointF(x, 0), QPointF(x, self.height()))
        p.setBrush(COL["red"])
        p.drawPolygon([QPointF(x - 6, 0), QPointF(x + 6, 0), QPointF(x, 9)])
        p.end()

    def scene_at(self, x, y):
        if not (self.row_y(0) <= y < self.row_y(1)):
            return None
        t = self.t_of(x)
        for i, (a, b, *_r) in enumerate(self.scenes):
            if a <= t < b:
                return i
        return None

    def drop_index(self, x):
        t = self.t_of(x)
        for j, (a, b, *_r) in enumerate(self.scenes):
            if t < (a + b) / 2:
                return j
        return len(self.scenes)

    def mousePressEvent(self, e):
        x, y = e.position().x(), e.position().y()
        if e.button() == Qt.RightButton:
            i = self.scene_at(x, y)
            if i is not None:
                self.scene_menu.emit(i, e.globalPosition().toPoint())
            return
        i = self.scene_at(x, y)
        if i is not None:
            a, b = self.scenes[i][0], self.scenes[i][1]
            mode = "resize" if abs(x - self.x_of(b)) <= 7 else "move"
            self._drag = {"mode": mode, "i": i, "x0": x, "x": x, "min_end": self.voice_ends[i] if
                          i < len(self.voice_ends) else b}
        if x >= HEAD:
            self.seek.emit(self.t_of(x))

    def mouseMoveEvent(self, e):
        x = e.position().x()
        if self._drag is not None and e.buttons() & Qt.LeftButton:
            self._drag["x"] = x
            self.setCursor(Qt.SizeHorCursor if self._drag["mode"] == "resize" else Qt.ClosedHandCursor)
            self.update()
            return
        if e.buttons() & Qt.LeftButton and x >= HEAD:
            self.seek.emit(self.t_of(x))
        h = self.scene_at(x, e.position().y())
        if h is not None and abs(x - self.x_of(self.scenes[h][1])) <= 7:
            self.setCursor(Qt.SizeHorCursor)
        else:
            self.setCursor(Qt.ArrowCursor)
        if h != self._hover:
            self._hover = h
            self.update()
        if h is not None:
            self.setToolTip(f"Cảnh {h + 1}: {self.scenes[h][2]}\nKéo để đổi thứ tự, kéo mép phải để kéo dài cảnh "
                            f"(thêm khoảng lặng), bấm đúp để sửa, chuột phải để đổi nhanh")

    def mouseReleaseEvent(self, e):
        d, self._drag = self._drag, None
        self.setCursor(Qt.ArrowCursor)
        if not d or abs(d["x"] - d["x0"]) <= 4:
            self.update()
            return
        if d["mode"] == "resize":
            self.scene_resized.emit(d["i"], max(d["min_end"], self.t_of(d["x"])))
        else:
            j = self.drop_index(d["x"])
            if j > d["i"]:
                j -= 1
            if j != d["i"]:
                self.scene_moved.emit(d["i"], j)
        self.update()

    def mouseDoubleClickEvent(self, e):
        i = self.scene_at(e.position().x(), e.position().y())
        if i is not None:
            self.open_scene.emit(i)

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.pps = max(3.0, min(160.0, self.pps * (1.15 if e.angleDelta().y() > 0 else 1 / 1.15)))
            self.relayout()
            e.accept()
        else:
            e.ignore()


class TimelinePage(Page):
    def __init__(self, state):
        super().__init__(state, "Bước 5", "Timeline và bản nháp",
                         "Bản nháp nhẹ để xem nhanh. Sửa cảnh nào thì chỉ cảnh đó dựng lại. Ctrl + lăn chuột để "
                         "phóng to rãnh, Space để phát / dừng.")
        self.actions.addWidget(button("Làm hết tới bản nháp", "Gold", self.all_to_draft,
                                      "Tìm nguồn, viết kịch bản, đọc giọng, vẽ ảnh, dựng nháp: phần nào chưa có thì làm"))
        self.draft_btn = button("Dựng bản nháp", "Primary", self.draft)
        self.actions.addWidget(self.draft_btn)
        self.actions.addWidget(button("Sang dựng bản đẹp  →", "Gold", lambda: self.state.goto.emit("export", {})))

        split = QSplitter(Qt.Vertical)
        self.lay.addWidget(split, 1)
        top = QWidget()
        th = QHBoxLayout(top)
        th.setContentsMargins(0, 0, 0, 0)
        self.view = QStackedWidget()
        self.view.setMinimumHeight(260)
        self.live = QLabel()
        self.live.setAlignment(Qt.AlignCenter)
        self.live.setStyleSheet("background: #000; border-radius: 8px;")
        self.view.addWidget(self.live)
        self.video = None
        self.mp = None
        try:
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
            from PySide6.QtMultimediaWidgets import QVideoWidget
            self.video = QVideoWidget()
            self.video.setStyleSheet("background: #000;")
            self.mp = QMediaPlayer(self)
            self.ao = QAudioOutput(self)
            self.mp.setAudioOutput(self.ao)
            self.mp.setVideoOutput(self.video)
            self.mp.positionChanged.connect(lambda ms: self._pos(ms / 1000))
            self.view.addWidget(self.video)
        except Exception:  # noqa: BLE001
            pass
        th.addWidget(self.view, 3)
        side_w = QWidget()
        side = QVBoxLayout(side_w)
        side.setContentsMargins(0, 0, 6, 0)
        self.ratio = QComboBox()
        self.ratio.addItem("Ngang 16:9 (YouTube)", "16x9")
        self.ratio.addItem("Dọc 9:16 (Shorts)", "9x16")
        self.ratio.activated.connect(lambda _: self.load_video())
        side.addWidget(label("Khung", "Muted"))
        side.addWidget(self.ratio)
        self.mood = QComboBox()
        for k in S.MUSIC_ORDER:
            self.mood.addItem(S.MUSIC_MOODS[k], k)
        self.mood.activated.connect(self.save_music)
        side.addWidget(label("Nhạc nền", "Muted"))
        side.addWidget(self.mood)
        self.vol = QSlider(Qt.Horizontal)
        self.vol.setRange(0, 100)
        self.vol.sliderReleased.connect(self.save_music)
        side.addWidget(label("Độ to nhạc", "Muted"))
        side.addWidget(self.vol)
        side.addSpacing(8)
        pr = QHBoxLayout()
        self.play_btn = button("▶", "", self.toggle)
        pr.addWidget(self.play_btn)
        self.time = label("0:00.0", "H2")
        pr.addWidget(self.time)
        side.addLayout(pr)
        side.addSpacing(6)
        side.addWidget(label("Shorts 60 giây", "Muted"))
        srow = QHBoxLayout()
        srow.addWidget(button("Bắt đầu từ đây", "", self.shorts_here,
                              "Đoạn Shorts bắt đầu ở đầu phát, dài tối đa 60 giây (dải vàng trên thước)"))
        srow.addWidget(button("Tự chọn", "", self.shorts_auto, "Để tool tự chọn đoạn hay nhất"))
        side.addLayout(srow)
        self.shorts_lbl = label("", "Muted", True)
        side.addWidget(self.shorts_lbl)
        self.info = label("", "Muted", True)
        side.addWidget(self.info)
        side.addStretch(1)
        side_scroll = QScrollArea()          # màn nhỏ: cột bên cuộn được, chữ không chồng lên nhau
        side_scroll.setWidget(side_w)
        side_scroll.setWidgetResizable(True)
        side_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        side_scroll.setMinimumWidth(230)
        side_scroll.setMaximumWidth(320)
        th.addWidget(side_scroll, 1)
        split.addWidget(top)

        bottom = QWidget()
        bv = QVBoxLayout(bottom)
        bv.setContentsMargins(0, 0, 0, 0)
        self.tracks = Tracks()
        self.scroll = QScrollArea()
        self.scroll.setWidget(self.tracks)
        self.scroll.setWidgetResizable(False)
        self.scroll.setFixedHeight(self.tracks.height() + 18)
        self.scroll.setStyleSheet("QScrollArea { background: #16171a; border: 1px solid #33363d; border-radius: 8px; }")
        bv.addWidget(self.scroll)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(800)
        self.log.setPlaceholderText("Nhật ký công việc")
        bv.addWidget(self.log, 1)
        split.addWidget(bottom)
        split.setSizes([420, 360])

        self.tracks.seek.connect(self.seek)
        self.tracks.open_scene.connect(lambda i: self.state.goto.emit(
            "scenes" if self.p and self.p.engine == "media" else "script", {"scene": i}))
        self.tracks.scene_menu.connect(self.menu)
        self.tracks.scene_moved.connect(self.move_scene)
        self.tracks.scene_resized.connect(self.resize_scene)
        QShortcut(QKeySequence(Qt.Key_Space), self, self.toggle)
        QShortcut(QKeySequence.Undo, self, self.undo)
        self.live_timer = QTimer(self)
        self.live_timer.setInterval(700)
        self.live_timer.timeout.connect(self.show_live)
        r = state.runner
        r.started.connect(self._started)
        r.finished.connect(self._finished)
        r.failed.connect(lambda n, m: self._stop_live())
        r.stopped.connect(lambda n: self._stop_live())
        r.log.connect(self.log.appendPlainText)
        r.event.connect(self._ev)

    # ------------------------------------------------------------ dữ liệu
    def _fill_moods(self):
        """Nhạc nền: Video thuyết minh có thêm nhạc trang trọng, tươi sáng, truyền cảm hứng."""
        media = self.p.engine == "media"
        if getattr(self, "_moods_for", None) == media:
            return
        self._moods_for = media
        self.mood.clear()
        keys = list(S.MUSIC_ORDER)
        if media:
            keys = ["trang_trong", "tuoi_sang", "cam_hung", "explore", "news", "sad", "none"]
        from ...audio.mix import MOODS
        for k in keys:
            self.mood.addItem(S.MUSIC_MOODS.get(k) or MOODS.get(k, k), k)

    def reload(self):
        self._fill_moods()
        d = self.p.data
        v = self.state.cfg["video"]
        mood = d.get("music_mood") or v.get("music_mood") or ""
        if not mood:
            from ...pipeline import default_mood
            mood = default_mood(self.p)
        self.mood.setCurrentIndex(max(0, self.mood.findData(mood)))
        self.vol.setValue(int(100 * float(d.get("music_volume", v.get("music_volume", 0.5)))))
        self.build_tracks()
        self.load_video()

    def on_data(self, part):
        if part in ("script", "voice", "images", "media", "match", "narration"):
            self.build_tracks()

    def build_tracks(self):
        tl = self.p.data["voice"].get("timeline")
        if not tl:
            self.tracks.set_data(0, [], [], None, [])
            self.info.setText("Chưa có giọng đọc. Làm bước Giọng đọc trước, rồi bấm Dựng bản nháp.")
            return
        sents = self.p.sentences()
        ts = tl["sentences"]
        flags = {f["index"] for f in self.p.data["voice"].get("flags") or []}
        times = scene_times(self.p.scenes, ts, tl["duration"])
        prev = (self.p.data.get("previews") or {}).get(self.ratio.currentData() or "16x9", {})
        scenes, marks = [], []
        for i, sc in enumerate(self.p.scenes):
            a, b, _ = times[i]
            b = times[i + 1][0] if i + 1 < len(times) else tl["duration"]
            pm = None
            th = (prev.get(str(i)) or {}).get("thumb")
            if th and os.path.exists(th):
                pm = QPixmap(th)
            scenes.append((a if i else 0.0, b, sc.get("title", ""), bool(sc.get("hit")), sc.get("style"), pm))
            marks.append((a, "cut"))
            if sc.get("hit"):
                k = int(sc.get("hit_sentence", 0) or 0)
                ss = [s for s in ts if s["scene"] == i]
                if ss:
                    marks.append((ss[min(k, len(ss) - 1)]["start"], "hit"))
        srow = []
        for k, s in enumerate(ts):
            kw = sents[k]["keywords"] if k < len(sents) else []
            srow.append((s["start"], s["end"], s.get("text", ""), k in flags, kw))
        wave = None
        wav = os.path.join(self.p.sub("voice"), "voice.wav")
        if os.path.exists(wav):
            try:
                import soundfile as sf
                a, sr = sf.read(wav, dtype="float32", always_2d=True)
                a = np.abs(a.mean(1))
                n = max(1, len(a) // 4000)
                w = a[: n * 4000].reshape(4000, n).max(1) if len(a) >= 4000 else a
                wave = w / max(1e-6, float(w.max()))
            except Exception:  # noqa: BLE001
                wave = None
        ends = []     # mép phải nhỏ nhất của mỗi cảnh: khi khoảng lặng trước cảnh sau bằng 0
        for i in range(len(self.p.scenes)):
            nxt = [s for s in ts if s["scene"] == i + 1]
            if nxt and i + 1 < len(self.p.scenes):
                first = next((x for x in self.p.scenes[i + 1].get("say", []) if isinstance(x, dict)), {})
                ends.append(nxt[0]["start"] - float(first.get("pause", 0) or 0))
            else:
                ends.append(scenes[i][1])
        self.tracks.set_data(tl["duration"], scenes, srow, wave, marks, ends)
        self.show_shorts()
        self.info.setText(f"{len(scenes)} cảnh · {len(ts)} câu · {tl['duration'] / 60:.1f} phút"
                          + (f" · {len(flags)} câu cần nghe lại" if flags else ""))

    def load_video(self):
        ratio = self.ratio.currentData() or "16x9"
        path = os.path.join(self.p.folder, "draft", f"draft_{ratio}.mp4")
        if self.mp is not None and os.path.exists(path):
            self.mp.stop()
            self.mp.setSource(QUrl.fromLocalFile(path))
            self.view.setCurrentWidget(self.video)
            self.mp.pause()
        else:
            if self.mp is not None:
                self.mp.setSource(QUrl())
            self.live.setText("Chưa có bản nháp. Bấm “Dựng bản nháp”.")
            self.view.setCurrentWidget(self.live)
        self.build_tracks()

    # ------------------------------------------------------------ phát
    def _pos(self, t):
        self.tracks.set_pos(t)
        self.time.setText(fmt(t))
        x = self.tracks.x_of(t)
        bar = self.scroll.horizontalScrollBar()
        w = self.scroll.viewport().width()
        if not (bar.value() + HEAD < x < bar.value() + w - 40):
            bar.setValue(int(max(0, x - w * 0.3)))

    def toggle(self):
        if self.mp is None or self.view.currentWidget() is not self.video:
            return
        from PySide6.QtMultimedia import QMediaPlayer
        if self.mp.playbackState() == QMediaPlayer.PlayingState:
            self.mp.pause()
            self.play_btn.setText("▶")
        else:
            self.mp.play()
            self.play_btn.setText("❚❚")

    def seek(self, t):
        self.tracks.set_pos(t)
        self.time.setText(fmt(t))
        if self.mp is not None:
            self.mp.setPosition(int(t * 1000))

    # ------------------------------------------------------------ sửa nhanh
    def menu(self, i, pos):
        sc = self.p.scenes[i]
        m = QMenu(self)
        if self.p.engine == "media":
            from ...render.media.layouts import LAYOUTS
            m.addAction("Sửa cảnh này", lambda: self.state.goto.emit("scenes", {"scene": i}))
            sub = m.addMenu("Bố cục")
            for k, t in LAYOUTS.items():
                a = sub.addAction(t, lambda k=k: self.quick(i, "layout", k))
                a.setCheckable(True)
                a.setChecked(sc.get("layout") == k)
            m.exec(pos)
            return
        m.addAction("Sửa cảnh này", lambda: self.state.goto.emit("script", {"scene": i}))
        m.addAction(("Bỏ" if sc.get("hit") else "Đánh dấu") + " cảnh kịch tính", lambda: self.quick(i, "hit", not sc.get("hit")))
        for key, order, title in (("tone", S.TONE_ORDER, "Tông màu"), ("camera", S.CAMERA_ORDER, "Camera"),
                                  ("style", S.STYLE_ORDER, "Kiểu dựng"), ("transition", S.TRANSITION_ORDER, "Chuyển cảnh")):
            sub = m.addMenu(title)
            grp = {"tone": "tone", "camera": "camera", "style": "style", "transition": "transition"}[key]
            for k in order:
                a = sub.addAction(S.label(grp, k), lambda k=k, key=key: self.quick(i, key, k))
                a.setCheckable(True)
                a.setChecked(sc.get(key) == k)
        m.exec(pos)

    def quick(self, i, key, val):
        self.p.snapshot()
        self.p.scenes[i][key] = val
        self.state.touch("script")
        self.log.appendPlainText(f"Cảnh {i + 1}: đổi {key}. Bấm Dựng bản nháp để xem (chỉ cảnh này dựng lại).")

    def undo(self):
        if self.p and self.p.undo():
            self.state.touch("script")

    def save_music(self, *_):
        self.p.data["music_mood"] = self.mood.currentData()
        self.p.data["music_volume"] = self.vol.value() / 100
        self.p.save()

    # ------------------------------------------------------------ Shorts
    def show_shorts(self):
        tl = self.p.data["voice"].get("timeline")
        if not tl:
            self.tracks.shorts = None
            self.shorts_lbl.setText("")
            return
        rng = self.p.data.get("shorts_range")
        if rng:
            a, b = rng
            how = "anh chọn"
        else:
            from ...pipeline import Hooks, Steps
            try:
                a, b = Steps(self.p, self.state.cfg, Hooks()).shorts_window()
            except Exception:  # noqa: BLE001
                a, b = 0.0, min(60.0, tl["duration"])
            how = "tool tự chọn"
        self.tracks.shorts = (a, b)
        self.tracks.update()
        self.shorts_lbl.setText(f"Đoạn {fmt(a)[:-2]} đến {fmt(b)[:-2]} ({how})")

    def shorts_here(self):
        tl = self.p.data["voice"].get("timeline")
        if not tl:
            return
        a = max(0.0, min(self.tracks.pos, tl["duration"] - 5))
        sents = [s for s in tl["sentences"] if s["start"] >= a - 0.05 and s["end"] <= a + 60]
        b = (sents[-1]["end"] + 1.0) if sents else min(a + 60, tl["duration"])
        self.p.data["shorts_range"] = [round(a, 2), round(min(b, tl["duration"], a + 60), 2)]
        self.p.save()
        self.show_shorts()

    def shorts_auto(self):
        self.p.data.pop("shorts_range", None)
        self.p.save()
        self.show_shorts()

    # ------------------------------------------------------------ kéo thả cảnh
    def _rebuild(self, msg):
        self.state.touch("script")
        self.log.appendPlainText(msg)
        ratio = self.ratio.currentData() or "16x9"
        if self.mp is not None:
            self.mp.stop()
            self.mp.setSource(QUrl())
        # ghép lại giọng (câu cũ không đọc lại) rồi dựng nháp: chỉ cảnh thay đổi dựng lại
        self.run("draft", lambda st: (st.voice(), st.draft(ratio)), "Dựng bản nháp")

    def move_scene(self, i, j):
        self.p.snapshot()
        sc = self.p.scenes.pop(i)
        self.p.scenes.insert(j, sc)
        self.p.data.pop("shorts_range", None)
        self.p.save()
        self._rebuild(f"Chuyển cảnh {i + 1} tới vị trí {j + 1}. Đang ghép lại giọng và dựng nháp.")

    def resize_scene(self, i, t_end):
        """Kéo dài cảnh i = thêm khoảng lặng trước câu đầu của cảnh sau (lời đọc giữ nguyên, hình cảnh i ở lâu hơn)."""
        if i + 1 >= len(self.p.scenes):
            info(self, "Cảnh cuối", "Cảnh cuối dài theo lời đọc và màn hình nguồn, không kéo dài được.")
            self.build_tracks()
            return
        nxt = [x for x in self.p.scenes[i + 1].get("say", []) if isinstance(x, dict)]
        if not nxt:
            return
        base = self.tracks.voice_ends[i]
        old = float(nxt[0].get("pause", 0) or 0)
        new = round(max(0.0, min(15.0, t_end - base)), 2)
        if abs(new - old) < 0.05:
            self.build_tracks()
            return
        self.p.snapshot()
        nxt[0]["pause"] = new
        self.p.save()
        self._rebuild(f"Cảnh {i + 1}: thêm {new:.1f}s lặng ở cuối cảnh (trước đó {old:.1f}s). "
                      "Đang ghép lại giọng và dựng nháp.")

    # ------------------------------------------------------------ dựng
    def draft(self):
        if not self.p.data["voice"].get("timeline"):
            info(self, "Chưa có giọng", "Anh làm bước Giọng đọc trước.")
            return
        self.save_music()
        ratio = self.ratio.currentData() or "16x9"
        if self.mp is not None:
            self.mp.stop()
            self.mp.setSource(QUrl())
        self.run("draft", lambda st: st.draft(ratio), "Dựng bản nháp")

    def all_to_draft(self):
        if self.mp is not None:
            self.mp.stop()
            self.mp.setSource(QUrl())
        self.run("draft", lambda st: st.run_to_draft(), "Làm tới bản nháp")

    def _started(self, name):
        if name in ("Dựng bản nháp", "Làm tới bản nháp", "Dựng bản đẹp"):
            self.view.setCurrentWidget(self.live)
            self.live.setText("Đang dựng…")
            self.live_timer.start()

    def show_live(self):
        for p in (os.path.join(self.p.folder, "draft", self.ratio.currentData() or "16x9", "live.jpg"),
                  os.path.join(self.p.folder, "work", "live.jpg")):
            if os.path.exists(p):
                pm = QPixmap(p)
                if not pm.isNull():
                    self.live.setPixmap(pm.scaled(self.live.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
                    return

    def _stop_live(self):
        self.live_timer.stop()
        if self.p:
            self.load_video()

    def _finished(self, name, res):
        self._stop_live()
        if name == "draft" and self.p:
            self.build_tracks()

    def _ev(self, kind, d):
        if kind == "scene_preview" and self.isVisible():
            self.build_tracks()
