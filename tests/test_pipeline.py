"""Chạy thông từ giọng (giả) tới bản nháp, sửa một cảnh chỉ dựng lại cảnh đó, xuất phụ đề và kiểm tra."""
import json
import os

import numpy as np
import soundfile as sf

from dvt.selftest import SCENES


def make(root, n=2):
    extra = dict(json.loads(json.dumps(SCENES[0])), id="ket", title="Kết", hit=False, style="notebook",
                 say=["Vụ việc vẫn đang được điều tra."])
    from dvt import config as C
    from dvt.pipeline import Hooks, Steps
    from dvt.story.project import Project, new_sentence
    from dvt.text import normalize
    p = Project.create("Thử", "case")
    scenes = []
    for sc in (SCENES + [extra])[:n]:
        sc = json.loads(json.dumps(sc))
        sc["say"] = [new_sentence(x, x, ["S1"]) for x in sc["say"]]
        scenes.append(sc)
    p.data["script"] = {"title": "Thử", "hook": "", "warning": "Đang điều tra.", "scenes": scenes}
    p.data["sources"] = [{"id": "S1", "kind": "link", "url": "https://example.com/a", "title": "A", "outlet": "B",
                          "used": True}]
    p.save()
    cfg = C.load()
    cfg["whisper"]["enabled"] = False
    cfg["image"]["ai_fill"] = False
    cfg["video"]["workers"] = 2
    st = Steps(p, cfg, Hooks())
    nz = normalize.Normalizer({}, "nghìn")
    rng = np.random.default_rng(0)
    for x in p.sentences():
        sp = nz.spoken(x["spoken"])
        n_ = int(len(sp.split()) / 2.8 * 48000)
        sf.write(os.path.join(p.sub("voice"), st.voice_key(sp) + ".wav"),
                 (rng.normal(0, 0.05, n_)).astype(np.float32), 48000)
    return p, cfg, st


def test_voice_draft_and_edit(root):
    p, cfg, st = make(root, 3)
    tl = st.voice()
    assert tl["duration"] > 5
    assert len(tl["sentences"]) == 5
    d1 = st.draft("16x9")
    assert os.path.exists(d1)
    segs1 = {k: v["video"] for k, v in p.data["previews"]["16x9"].items()}
    p.scenes[2]["tone"] = "red_alert"
    p.save()
    st.draft("16x9")
    segs2 = {k: v["video"] for k, v in p.data["previews"]["16x9"].items()}
    assert segs1["0"] == segs2["0"]          # cảnh không sửa giữ nguyên
    assert segs1["2"] != segs2["2"]          # cảnh sửa được dựng lại


def test_exports_and_qa(root):
    from dvt import exports, qa
    p, cfg, st = make(root)
    tl = st.voice()
    out = st.out_dir()
    srt = exports.srt(tl, os.path.join(out, "a.srt"))
    text = open(srt, encoding="utf-8-sig").read()
    assert "00:00:0" in text and "-->" in text
    items = qa.check(p, cfg)
    assert all(x["level"] in ("error", "warn", "info") for x in items)
    p.scenes[0]["say"][0]["sources"] = []
    assert any(x["level"] == "error" for x in qa.check(p, cfg))
