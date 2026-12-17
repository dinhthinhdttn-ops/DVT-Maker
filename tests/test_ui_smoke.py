"""Mở cửa sổ ẩn, đi qua mọi trang khi chưa và khi đã mở một video."""
import os

import pytest

pytest.importorskip("PySide6.QtWidgets")


def test_pages(root):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from dvt.story.project import Project
    from dvt.ui.main_window import STEPS, TOOLS, MainWindow
    w = MainWindow(app)
    w.show()
    names = [s[0] for s in STEPS] + [t[0] for t in TOOLS]
    for n in names:
        w.goto(n, {})
        app.processEvents()
    p = Project.create("Thử giao diện", "analysis")
    w.state.open(p)
    for n in names:
        w.goto(n, {})
        app.processEvents()
        assert w.stack.currentWidget() is w.pages[n]
    w.goto("script", {"scene": 0})
    app.processEvents()
    w.close()
