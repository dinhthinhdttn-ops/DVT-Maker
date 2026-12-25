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


def test_custom_kind_and_theme(root):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from dvt.render.media import themes as T
    from dvt.render.media.renderer import MediaRenderer
    from dvt.story import kinds as K
    from dvt.ui.media_preview import sample_plan
    from dvt.ui.pages.media_pages import KindDialog, ThemeDialog
    d = KindDialog(None, "so_sanh", "giay_sang", True)
    d.name.setText("So sánh giá chè")
    d._ok()
    assert d.key in K.all_kinds() and K.get(d.key)["theme"] == "giay_sang" and K.get(d.key).get("custom")
    t = ThemeDialog(None, "do_vang")
    t.accent = "#33cc99"
    t.name.setText("Đỏ xanh của tôi")
    t._ok()
    app.processEvents()
    assert t.key in T.order() and T.get(t.key)["accent"] == "#33cc99"
    r = MediaRenderer(sample_plan(t.key), "16x9", scale=0.2)
    assert r.frame(3.0).mean() > 5


def test_scene_block_editor(root):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QTableWidgetItem
    app = QApplication.instance() or QApplication([])
    from dvt import config as C
    from dvt import sample_media as SM
    from dvt.pipeline import Hooks, Steps
    from dvt.story.project import Project
    from dvt.ui.main_window import MainWindow
    w = MainWindow(app)
    w.show()
    p = Project.create("Sửa khối", "media", engine="media")
    Steps(p, C.load(), Hooks()).set_narration(SM.NARRATION, use_ai=False)
    w.state.open(p)
    w.goto("scenes", {"scene": 3})
    app.processEvents()
    pg = w.pages["scenes"]
    i = next(k for k, sc in enumerate(p.scenes) if sc.get("blocks"))
    pg.list.setCurrentRow(i)
    pg.btype.setCurrentIndex(pg.btype.findData("quy_trinh"))
    pg._btype_changed()
    pg.table.setRowCount(2)
    pg.table.setItem(0, 0, QTableWidgetItem("Bước một"))
    pg.table.setItem(0, 1, QTableWidgetItem("1"))
    pg.table.setItem(1, 0, QTableWidgetItem("Bước hai"))
    pg.save()
    b = p.scenes[i]["blocks"][0]
    assert b["type"] == "quy_trinh" and [x["text"] for x in b["items"]] == ["Bước một", "Bước hai"]
    assert b["items"][0]["from"] == p.scenes[i]["say"][0]["id"]
    w.close()
