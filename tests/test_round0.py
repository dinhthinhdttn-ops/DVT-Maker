"""Đợt 0: chọn bộ dựng, chia đoạn khoảng 20 giây, giữ đoạn đã dựng, không để lại đoạn dở."""
import json
import os

import numpy as np
import soundfile as sf


def _project(root):
    from dvt import config as C
    from dvt.pipeline import Hooks, Steps
    from dvt.selftest import SCENES
    from dvt.story.project import Project, new_sentence
    from dvt.text import normalize
    p = Project.create("Đợt 0", "case")
    scenes = []
    for sc in SCENES:
        sc = json.loads(json.dumps(sc))
        sc["say"] = [new_sentence(x, x, ["S1"]) for x in sc["say"]]
        scenes.append(sc)
    p.data["script"] = {"title": p.title, "scenes": scenes}
    p.save()
    cfg = C.load()
    cfg["whisper"]["enabled"] = False
    st = Steps(p, cfg, Hooks())
    nz = normalize.Normalizer({}, "nghìn")
    rng = np.random.default_rng(1)
    for x in p.sentences():
        sp = nz.spoken(x["spoken"])
        n = int(len(sp.split()) / 2.8 * 48000)
        sf.write(os.path.join(p.sub("voice"), st.voice_key(sp) + ".wav"), rng.normal(0, .08, n).astype(np.float32),
                 48000)
    st.voice()
    return p, st


def test_old_project_is_desk(root):
    from dvt.render.factory import engine_of, make_renderer
    from dvt.render.scene import Renderer
    p, st = _project(root)
    p.data.pop("engine", None)
    pl = st.plan("16x9")
    assert engine_of(pl) == "desk" and p.engine == "desk"
    assert isinstance(make_renderer(pl, "16x9", 0.25, p.sub("cache", "tex")), Renderer)


def test_segments_resume_and_keep(root):
    from dvt.render import chunk
    p, st = _project(root)
    pl = st.plan("16x9")
    pl["fps"] = 10
    path = st.write_plan(pl, "t.json")
    seg = p.sub("work", "seg_t")
    logs = []
    a = chunk.render_parallel(path, "16x9", seg, scale=0.15, workers=2, cache=p.sub("cache", "tex"),
                              frame_range=(0, 60), log=logs.append)
    assert len(a) >= 2 and all(os.path.exists(x) for x in a)
    assert not [f for f in os.listdir(seg) if f.endswith(".part.mp4")]
    b = chunk.render_parallel(path, "16x9", seg, scale=0.15, workers=2, cache=p.sub("cache", "tex"),
                              frame_range=(0, 60), log=logs.append)
    assert a == b and logs[-1].startswith("Dựng 0/")
    # một đoạn dở (bị dừng) không được tính là xong
    os.remove(b[0])
    open(b[0] + ".part.mp4", "wb").write(b"x")
    c = chunk.render_parallel(path, "16x9", seg, scale=0.15, workers=2, cache=p.sub("cache", "tex"),
                              frame_range=(0, 60), log=logs.append)
    assert c == a and logs[-1].startswith("Dựng 1/") and os.path.getsize(c[0]) > 1000


def test_segment_bounds():
    from dvt.render.chunk import segment_bounds
    b = segment_bounds(0, 30 * 95, 30, 3)
    assert b[0] == (0, 600) and b[-1][1] == 30 * 95 and len(b) == 5
    s = segment_bounds(0, 300, 30, 3)
    assert len(s) == 3 and s[-1][1] == 300
