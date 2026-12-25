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
    # dự án đã dựng: số đo âm lượng, đoạn mở đầu, và một giá trị số lẫn trong outputs (bản cũ) không làm hỏng trang
    p.data["outputs"].update({"video_16x9": os.path.join(str(root), "khong-co.mp4"), "lufs_16x9": -14.2})
    p.data["render_info"] = {"lufs_16x9": -20.0, "intro_dur": 2.0}
    p.save()
    w.state.open(p)
    for n in names:
        w.goto(n, {})
        app.processEvents()
    w.close()


def test_media_pages(root):
    """Video thuyết minh: mở mọi trang ở cỡ cửa sổ nhỏ nhất, mở màn sửa bìa với cả 3 cách."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from dvt import config as C
    from dvt import sample_media as SM
    from dvt.pipeline import Hooks, Steps
    from dvt.story.project import Project
    from dvt.ui.cover_editor import CoverDialog
    from dvt.ui.main_window import STEPS_MEDIA, TOOLS, MainWindow
    from dvt.ui.pages.library import NewDialog
    w = MainWindow(app)
    w.resize(1060, 680)
    w.show()
    d = NewDialog(w, w.state.cfg)
    d.engine.set_value("media")
    app.processEvents()
    assert d.values()["engine"] == "media"
    d.close()
    p = Project.create("Thử giao diện thuyết minh", "media", engine="media")
    p.data.update({"kind": "tong_ket", "theme": "xanh_que"})
    st = Steps(p, C.load(), Hooks())
    st.set_narration(SM.NARRATION, use_ai=False)
    SM.make_set(os.path.join(str(root), "set"), 6, 0)
    st.add_media([os.path.join(str(root), "set")])
    st.match_media(use_ai=False)
    w.state.open(p)
    for n in [s[0] for s in STEPS_MEDIA] + [t[0] for t in TOOLS]:
        w.goto(n, {})
        app.processEvents()
        assert w.stack.currentWidget() is w.pages[n]
    assert not w.btns["topic"].isVisible() and w.btns["narr"].isVisible()
    w.goto("scenes", {"scene": 2})
    app.processEvents()
    w.pages["scenes"].save()
    for m in ("mau", "nen", "boc"):
        cd = CoverDialog(w, w.state, 0)
        cd.method.set_value(m)
        cd._method()
        cd.show()
        app.processEvents()
        assert cd.result()["mode"] == m
        cd.close()
    old = Project.create("Dự án cũ", "analysis")       # dự án Điều tra và phân tích vẫn mở với các bước cũ
    w.state.open(old)
    app.processEvents()
    assert w.btns["topic"].isVisible() and not w.btns["narr"].isVisible()
    w.close()
