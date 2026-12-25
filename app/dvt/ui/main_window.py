"""Cửa sổ chính: thanh bên trái theo các bước làm video, trang ở giữa, thanh việc đang chạy ở dưới."""
from __future__ import annotations

import time

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QPlainTextEdit,
                               QProgressBar, QPushButton, QStackedWidget, QToolButton, QVBoxLayout, QWidget, QDialog)

from .. import paths
from . import icons, theme
from .base import label
from .state import State

STEPS = [("library", "Thư viện", "library", None),
         ("topic", "1  Chủ đề và nguồn", "topic", "sources"),
         ("script", "2  Kịch bản", "script", "script"),
         ("voice", "3  Giọng đọc", "voice", "voice"),
         ("images", "4  Ảnh minh hoạ", "images", "images"),
         ("timeline", "5  Timeline và nháp", "timeline", "draft"),
         ("export", "6  Dựng và xuất", "export", "done")]
STEPS_MEDIA = [("library", "Thư viện", "library", None),
               ("narr", "1  Lời bình", "script", "script"),
               ("scenes", "2  Cảnh và bìa", "timeline", "script"),
               ("voice", "3  Giọng đọc", "voice", "voice"),
               ("media", "4  Ảnh và video", "images", "images"),
               ("timeline", "5  Timeline và nháp", "timeline", "draft"),
               ("export", "6  Dựng và xuất", "export", "done")]
TOOLS = [("assets", "Kho tư liệu", "assets"), ("lexicon", "Từ điển đọc", "lexicon"), ("settings", "Cài đặt", "settings")]


def _make(name, state):
    from .pages import assets, export, images, lexicon, library, script, settings, timeline, topic, voice
    if name in ("narr", "scenes", "media"):
        from .pages import media_pages as M
        return {"narr": M.NarrationPage, "scenes": M.ScenesPage, "media": M.MediaPage}[name](state)
    return {"library": library.LibraryPage, "topic": topic.TopicPage, "script": script.ScriptPage,
            "voice": voice.VoicePage, "images": images.ImagesPage, "timeline": timeline.TimelinePage,
            "export": export.ExportPage, "assets": assets.AssetsPage, "lexicon": lexicon.LexiconPage,
            "settings": settings.SettingsPage}[name](state)


class LogDialog(QDialog):
    def __init__(self, parent, text_edit_src):
        super().__init__(parent)
        self.setWindowTitle("Nhật ký")
        self.resize(820, 520)
        v = QVBoxLayout(self)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setPlainText(text_edit_src)
        v.addWidget(self.text)
        self.text.verticalScrollBar().setValue(self.text.verticalScrollBar().maximum())


class MainWindow(QMainWindow):
    def __init__(self, app=None):
        super().__init__()
        self.app = app
        self.setWindowTitle(paths.APP_NAME)
        self.resize(1440, 900)
        self.setMinimumSize(1060, 680)
        self.state = State()
        if app is not None:
            app.setStyleSheet(theme.qss(10.0))
        else:
            self.setStyleSheet(theme.qss(10.0))
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        mid = QHBoxLayout()
        mid.setSpacing(0)
        outer.addLayout(mid, 1)

        # ------------------------------------------------ thanh trái
        nav = QWidget()
        nav.setObjectName("Nav")
        nav.setFixedWidth(232)
        nv = QVBoxLayout(nav)
        nv.setContentsMargins(0, 18, 0, 12)
        nv.setSpacing(2)
        b = label("DVT MAKER", "Brand")
        b.setContentsMargins(20, 0, 0, 0)
        nv.addWidget(b)
        s = label("ĐIỀU TRA & PHÂN TÍCH", "BrandSub")
        s.setContentsMargins(20, 0, 0, 10)
        nv.addWidget(s)
        self.brand_sub = s
        self.proj_lbl = label("Chưa mở video nào", "Muted", True)
        self.proj_lbl.setContentsMargins(20, 4, 12, 12)
        nv.addWidget(self.proj_lbl)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.btns: dict[str, QToolButton] = {}
        self.step_box = QVBoxLayout()
        self.step_box.setSpacing(2)
        nv.addLayout(self.step_box)
        for key, text, ic, _stage in STEPS + STEPS_MEDIA:
            if key not in self.btns:
                self.step_box.addWidget(self._nav_btn(key, text, ic))
        self._engine = ""
        self._apply_engine("desk")
        nv.addSpacing(14)
        sep = label("CÔNG CỤ", "Kicker")
        sep.setContentsMargins(20, 0, 0, 4)
        nv.addWidget(sep)
        for key, text, ic in TOOLS:
            nv.addWidget(self._nav_btn(key, text, ic))
        nv.addStretch(1)
        ver = label("Phim tài liệu điều tra, phân tích\nkhông dùng ảnh mặt người thật", "Muted")
        ver.setContentsMargins(20, 0, 8, 0)
        nv.addWidget(ver)
        self.footer = ver
        mid.addWidget(nav)

        self.stack = QStackedWidget()
        mid.addWidget(self.stack, 1)
        self.pages: dict[str, QWidget] = {}

        # ------------------------------------------------ thanh dưới
        bar = QFrame()
        bar.setObjectName("Bar")
        bh = QHBoxLayout(bar)
        bh.setContentsMargins(16, 8, 16, 8)
        self.job = label("Sẵn sàng", "Muted")
        self.job.setMinimumWidth(200)
        bh.addWidget(self.job)
        self.prog = QProgressBar()
        self.prog.setRange(0, 1000)
        self.prog.setTextVisible(False)
        self.prog.setFixedHeight(8)
        bh.addWidget(self.prog, 1)
        self.step = label("", "Muted")
        self.step.setMinimumWidth(260)
        bh.addWidget(self.step)
        self.eta = label("", "Muted")
        bh.addWidget(self.eta)
        self.stop = QPushButton("Dừng")
        self.stop.setObjectName("Danger")
        self.stop.setEnabled(False)
        self.stop.clicked.connect(self.cancel)
        bh.addWidget(self.stop)
        logb = QPushButton("Nhật ký")
        logb.clicked.connect(self.show_log)
        bh.addWidget(logb)
        outer.addWidget(bar)
        self._log: list[str] = []
        self._last_prog = 0.0

        st = self.state
        st.goto.connect(self.goto)
        st.project_changed.connect(self._project)
        st.data_changed.connect(lambda _p: self._project_label())
        r = st.runner
        r.started.connect(self._started)
        r.progress.connect(self._progress)
        r.eta.connect(self._eta)
        r.log.connect(self._logline)
        r.finished.connect(self._finished)
        r.failed.connect(self._failed)
        r.stopped.connect(self._stopped)
        save = QAction(self)
        save.setShortcut(QKeySequence.Save)
        save.triggered.connect(lambda: self.state.project and self.state.project.save())
        self.addAction(save)
        self.goto("library", {})

    def _nav_btn(self, key, text, ic):
        b = QToolButton()
        b.setObjectName("NavBtn")
        b.setText("  " + text)
        b.setIcon(icons.icon(ic, theme.C["muted"], theme.C["text"]))
        b.setIconSize(QSize(18, 18))
        b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        b.setCheckable(True)
        b.setSizePolicy(b.sizePolicy().horizontalPolicy(), b.sizePolicy().verticalPolicy())
        b.setMinimumWidth(232)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda _=False, k=key: self.goto(k, {}))
        self.group.addButton(b)
        self.btns[key] = b
        return b

    # ------------------------------------------------ trang
    def page(self, name):
        if name not in self.pages:
            w = _make(name, self.state)
            self.pages[name] = w
            self.stack.addWidget(w)
        return self.pages[name]

    def goto(self, name, args=None):
        w = self.page(name)
        if w is not self.stack.currentWidget() and name != "timeline":
            self._fade_in(w)      # trang Timeline có khung video, không làm mờ được
        self.stack.setCurrentWidget(w)
        self.btns[name].setChecked(True)
        if args and hasattr(w, "focus_args"):
            QTimer.singleShot(0, lambda: w.focus_args(args))

    def _fade_in(self, w):
        """Chuyển trang mượt: trang mới hiện dần trong 0,18 giây."""
        from PySide6.QtCore import QEasingCurve, QPropertyAnimation
        from PySide6.QtWidgets import QGraphicsOpacityEffect
        eff = QGraphicsOpacityEffect(w)
        w.setGraphicsEffect(eff)
        a = QPropertyAnimation(eff, b"opacity", w)
        a.setDuration(180)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        a.setEasingCurve(QEasingCurve.OutCubic)
        a.finished.connect(lambda: w.setGraphicsEffect(None))
        a.start()
        self._page_anim = a

    def steps(self):
        return STEPS_MEDIA if self._engine == "media" else STEPS

    def _apply_engine(self, eng):
        if eng == self._engine:
            return
        self._engine = eng
        from ..story import kinds as K
        keys = [k for k, *_ in self.steps()]
        for b in self.btns.values():
            if self.step_box.indexOf(b) >= 0:
                self.step_box.removeWidget(b)
        for k in keys:                      # thứ tự nút theo các bước của loại video đang mở
            self.step_box.addWidget(self.btns[k])
        for key, b in self.btns.items():
            if key not in [t[0] for t in TOOLS]:
                b.setVisible(key in keys)
        for key, text, _ic, _st in self.steps():
            self.btns[key].setText("  " + text)
        if hasattr(self, "brand_sub"):
            self.brand_sub.setText(K.ENGINE_NAME.upper() if eng == "media" else "ĐIỀU TRA & PHÂN TÍCH")
        if hasattr(self, "footer"):
            self.footer.setVisible(eng != "media")

    def _project(self):
        p = self.state.project
        self._apply_engine(p.engine if p else "desk")
        self._project_label()

    def _project_label(self):
        p = self.state.project
        if not p:
            self.proj_lbl.setText("Chưa mở video nào")
            self.setWindowTitle(paths.APP_NAME)
            return
        self.proj_lbl.setText("ĐANG MỞ\n" + p.title)
        self.setWindowTitle(f"{p.title} · {paths.APP_NAME}")
        cur = p.data.get("stage", "")
        if self._engine == "media":
            import os
            d = p.data
            done = {"narr": bool(p.scenes), "scenes": bool(p.scenes),
                    "voice": bool((d.get("voice") or {}).get("timeline")),
                    "media": any(sc.get("shots") for sc in p.scenes),
                    "timeline": bool(d.get("outputs", {}).get("draft")) and os.path.exists(d["outputs"]["draft"]),
                    "export": cur == "done"}
            for key, text, _ic, stage in STEPS_MEDIA:
                if stage:
                    self.btns[key].setText("  " + text + ("  ✓" if done.get(key) else ""))
            return
        order = [s for _, _, _, s in STEPS if s]
        done = order.index(cur) if cur in order else -1
        for i, (key, text, _ic, stage) in enumerate(STEPS):
            if stage:
                mark = "  ✓" if order.index(stage) <= done else ""
                self.btns[key].setText("  " + text + mark)

    # ------------------------------------------------ việc nền
    def _started(self, label_):
        self.job.setText(label_)
        self.job.setObjectName("Warn")
        self.job.style().polish(self.job)
        self.prog.setValue(0)
        self.step.setText("")
        self.eta.setText("")
        self.stop.setEnabled(True)

    def _progress(self, stage, frac, text):
        now = time.time()
        if now - self._last_prog < 0.12 and frac < 0.999:
            return
        self._last_prog = now
        self.prog.setValue(int(max(0.0, min(1.0, frac)) * 1000))
        self.step.setText(text[:60])

    def _eta(self, sec):
        if sec <= 0:
            self.eta.setText("")
        else:
            m, s = divmod(int(sec), 60)
            self.eta.setText(f"còn ~{m}:{s:02d}")

    def _logline(self, line):
        self._log.append(time.strftime("%H:%M:%S ") + line)
        self._log = self._log[-3000:]

    def _done(self, text, obj="Muted"):
        self.job.setText(text)
        self.job.setObjectName(obj)
        self.job.style().polish(self.job)
        self.stop.setEnabled(False)
        self.eta.setText("")
        self._project_label()

    def _finished(self, name, res):
        self.prog.setValue(1000)
        self._done("✓ Xong", "Ok")
        self.state.data_changed.emit(name)

    def _failed(self, name, msg):
        self._done("✕ Có lỗi", "Err")
        self.state.data_changed.emit(name)
        QMessageBox.warning(self, "Có lỗi", msg[:1200] + "\n\nXem chi tiết ở nút Nhật ký dưới cùng.")

    def _stopped(self, name):
        self._done("Đã dừng", "Warn")
        self.state.data_changed.emit(name)

    def cancel(self):
        self.state.runner.cancel()
        self.step.setText("Đang dừng…")

    def show_log(self):
        LogDialog(self, "\n".join(self._log)).exec()

    def closeEvent(self, e):
        if self.state.runner.busy:
            if QMessageBox.question(self, "Đang chạy", "Đang có việc chạy. Dừng và thoát?") != QMessageBox.Yes:
                e.ignore()
                return
            self.state.runner.cancel()
        if self.state.project:
            self.state.project.save()
        super().closeEvent(e)
