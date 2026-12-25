"""Video thuyết minh: lời bình giữ nguyên chữ, số có nguồn, ghép ảnh theo luật, khung hình ổn định, bóc lớp bìa."""
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pytest
from PIL import Image, ImageDraw

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _words(t):
    return " ".join(t.split()).split()


def test_narration_kept_word_for_word():
    from dvt import sample_media as SM
    from dvt.story import kinds as K
    from dvt.story import narration as N
    doc = N.parse(SM.NARRATION)
    scenes, _title = N.build_scenes(doc, K.get("tong_ket"), True)
    said = [w for sc in scenes for s in sc["say"] for w in _words(s["display"])]
    assert said == _words(SM.NARRATION)                 # đọc cả tiêu đề: mọi chữ, đúng thứ tự
    scenes2, _ = N.build_scenes(doc, K.get("tong_ket"), False)
    said2 = " ".join(w for sc in scenes2 for s in sc["say"] for w in _words(s["display"]))
    for p in doc["parts"]:                              # không đọc tiêu đề: lời trong từng phần vẫn đủ
        for para in p["paras"]:
            assert " ".join(_words(" ".join(para) if isinstance(para, list) else para)) in said2
    assert N.check_numbers(scenes) == []                # mọi số trên màn hình có trong câu nguồn
    ids = [s["id"] for sc in scenes for s in sc["say"]]
    assert len(ids) == len(set(ids))


def test_number_without_source_is_caught():
    from dvt.story import narration as N
    scenes = [{"say": [{"id": "a", "display": "Có 12 xã đạt chuẩn."}],
               "blocks": [{"type": "so_lieu", "items": [{"value": "12 xã", "label": "đạt chuẩn", "from": "a"},
                                                         {"value": "99 hộ", "label": "bịa", "from": "a"},
                                                         {"value": "7 lớp", "label": "không nguồn"}]}]}]
    bad = N.check_numbers(scenes)
    assert [b["value"] for b in bad] == ["99 hộ", "7 lớp"]


def test_srt(tmp_path):
    from dvt.pipeline_media import parse_srt, srt_words
    p = tmp_path / "a.srt"
    p.write_text("1\n00:00:01,000 --> 00:00:02,500\nXin chào\n\n2\n00:00:03,000 --> 00:00:04,000\nbà con\n",
                 encoding="utf-8")
    cues = parse_srt(str(p))
    assert cues[0][:2] == (1.0, 2.5) and cues[1][2] == "bà con"
    ws = srt_words(cues)
    assert [w[0] for w in ws] == ["Xin", "chào", "bà", "con"]


def test_fonts_have_vietnamese():
    from fontTools.ttLib import TTFont
    from dvt.render.media import draw as D
    for fam, wt in (("montserrat", "ExtraBold"), ("montserrat", "Regular"), ("lora", "Bold")):
        p = D.font_path(fam, wt)
        assert p and os.path.exists(p), (fam, wt)
        cm = TTFont(p).getBestCmap()
        assert all(ord(c) in cm for c in "ỮẶỸữặỹĐđ"), p


def _project(root, n_img=10):
    from dvt import config as C
    from dvt import sample_media as SM
    from dvt.pipeline import Hooks, Steps
    from dvt.story.project import Project
    p = Project.create("Thử thuyết minh", "media", engine="media")
    p.data.update({"kind": "tong_ket", "theme": "do_vang"})
    st = Steps(p, C.load(), Hooks())
    st.set_narration(SM.NARRATION, use_ai=False)
    d = os.path.join(str(root), "set")
    SM.make_set(d, n_img, 0)
    st.add_media([d])
    st.match_media(use_ai=False)
    return p, st


def _timeline(p, per_word=0.33, gap=0.3):
    sents, t = [], 0.5
    for s in p.sentences():
        d = max(1.0, per_word * len(s["display"].split()))
        sents.append({"id": s["id"], "scene": s["scene"], "text": s["display"], "start": t, "end": t + d})
        t += d + gap
    return {"duration": t + 1.0, "sentences": sents, "source": "test"}


def test_matching_rules(root):
    p, _st = _project(root, 12)
    from dvt.story import match as MT
    used = [sh["src"] for sc in p.scenes for sh in sc.get("shots") or []]
    assert used and len(used) == len(set(used))             # không dùng lại ảnh
    items = p.data["media"]["items"]
    assert not any(items[s].get("dup_of") for s in used)    # không dùng ảnh trùng
    tl = _timeline(p)
    dur = {s["id"]: (s["start"], s["end"]) for s in tl["sentences"]}
    for sc in p.scenes:
        MT.spread_shots(sc, dur)
        say = [s["id"] for s in sc.get("say") or []]
        if not say or not sc.get("shots"):
            continue
        a, b = dur[say[0]][0], dur[say[-1]][1]
        ts = []
        for sh in sc["shots"]:
            sid, frac = sh["at"]
            s0, s1 = dur[sid]
            ts.append(s0 + (s1 - s0) * frac)
        ts = sorted(ts) + [b]
        gaps = [ts[i + 1] - ts[i] for i in range(len(ts) - 1)]
        assert min(gaps) >= 2.4 or len(gaps) == 1, (sc["id"], gaps)


def _render_hash(plan_path, t):
    from dvt.render.media.renderer import MediaRenderer
    plan = json.load(open(plan_path, encoding="utf-8"))
    r = MediaRenderer(plan, "16x9", scale=0.25, cache_dir=os.path.join(os.path.dirname(plan_path), "cache"))
    return hashlib.md5(r.frame(t).tobytes()).hexdigest()


def test_frames_deterministic_and_long_voice(root):
    p, st = _project(root, 8)
    tl = _timeline(p)
    p.data["voice"]["timeline"] = tl
    p.save()
    from dvt.story.media_plan import media_render_plan
    plan = media_render_plan(p, st.cfg)
    plan["fps"] = 25
    pp = os.path.join(str(root), "plan.json")
    json.dump(plan, open(pp, "w", encoding="utf-8"), ensure_ascii=False)
    ts = [1.0, tl["duration"] * 0.4, tl["duration"] * 0.8]
    h1 = [_render_hash(pp, t) for t in ts]
    h2 = [_render_hash(pp, t) for t in ts]
    assert h1 == h2
    code = ("import sys, json; sys.path.insert(0, %r); sys.path.insert(0, %r);"
            "from test_media import _render_hash; print(json.dumps([_render_hash(%r, t) for t in %r]))"
            % (os.path.join(ROOT, "app"), os.path.join(ROOT, "tests"), pp, ts))
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=dict(os.environ))
    assert out.returncode == 0, out.stderr[-2000:]
    assert json.loads(out.stdout.strip().splitlines()[-1]) == h1
    # giọng dài hơn 10%: vẫn khớp, không có khung đen
    for s in tl["sentences"]:
        s["start"] *= 1.1
        s["end"] *= 1.1
    tl["duration"] *= 1.1
    plan2 = media_render_plan(p, st.cfg, timeline=tl)
    from dvt.render.media.renderer import MediaRenderer
    r = MediaRenderer(plan2, "16x9", scale=0.2, cache_dir=os.path.join(str(root), "cache2"))
    for t in np.linspace(0.8, r.duration - 1.0, 14):
        assert r.frame(float(t)).mean() > 8, t


def test_long_text_fits():
    from dvt.render.media.renderer import MediaRenderer
    from dvt.render.media.themes import get
    long = "Hội nghị tiếp xúc cử tri với đại biểu Hội đồng nhân dân tỉnh trước kỳ họp thường lệ giữa năm"
    sents = [{"id": "a", "scene": 0, "text": long, "start": 0.3, "end": 5.0}]
    sc = {"id": "c", "layout": "khoi", "title": long.upper(), "say": [{"id": "a", "display": long}],
          "blocks": [{"type": "so_lieu", "items": [{"value": "1.234.567.890 đồng", "label": long, "at": ["a", 0.1]},
                                                    {"value": "14/14 khu dân cư", "label": long, "at": ["a", 0.2]}]}]}
    for th in ("do_vang", "giay_sang"):
        for ratio in ("16x9", "9x16"):
            plan = {"engine": "media", "theme": th, "theme_data": get(th), "fps": 25, "scenes": [sc],
                    "timeline": {"duration": 6.0, "sentences": sents}, "brand": {}, "credits": {}, "subtitles": True}
            r = MediaRenderer(plan, ratio, scale=0.25)
            f = r.frame(4.5)
            assert f.shape[0] > 0 and f.mean() > 5


def test_cover_split_plain(tmp_path):
    from dvt.render.media import draw as D
    from dvt.story import cover_split as CS
    W, H = 1280, 720
    im = Image.new("RGB", (W, H), (160, 22, 28))
    d = ImageDraw.Draw(im)
    from PIL import ImageFont
    f = ImageFont.truetype(D.font_path("montserrat", "ExtraBold"), 64)
    f2 = ImageFont.truetype(D.font_path("montserrat", "Bold"), 34)
    d.text((W // 2, 330), "CHĂM LO AN SINH XÃ HỘI", font=f, fill=(255, 214, 90), anchor="mm")
    d.text((W // 2, 410), "Ủy ban xã Đức Lương năm 2026", font=f2, fill=(255, 214, 90), anchor="mm")
    p = str(tmp_path / "bia.png")
    im.save(p)
    regs = CS.find_text_regions(CS.load(p))
    assert sum(1 for r in regs if r["kind"] == "text") == 2
    res = CS.split(p, regs, str(tmp_path / "out"))
    assert res["ok"], res["check"]
    words = [L for L in res["layers"] if L["kind"] == "text"]
    assert len([w for w in words if w["line"] == 0]) == 6 and len([w for w in words if w["line"] == 1]) == 7
    # dấu đi cùng chữ: lớp "HỘI" chứa cả dấu nặng dưới chữ Ô (cao hơn chữ không dấu)
    hoi = [w for w in words if w["line"] == 0][-1]
    lo = [w for w in words if w["line"] == 0][1]
    assert hoi["box"][3] > lo["box"][3]
    cv = CS.retype(res)
    assert cv["mode"] == "nen" and len(cv["lines"]) == 2


def test_all_blocks_render():
    from dvt.render.media import blocks as B
    from dvt.render.media.renderer import MediaRenderer
    from dvt.render.media.themes import get
    names = [n for n in B.NAMES if B.get(n) is not None]
    assert "ban_do" not in B.available()          # bản đồ ẩn tới khi có dữ liệu đủ Hoàng Sa, Trường Sa
    sents = [{"id": f"s{i}", "scene": i, "text": "câu", "start": 0.5 + 4 * i, "end": 3.5 + 4 * i}
             for i in range(len(names))]
    scenes = [{"id": f"c{i}", "layout": "khoi", "say": [{"id": f"s{i}", "display": "câu"}],
               "blocks": [dict(B.get(n).SAMPLE)]} for i, n in enumerate(names)]
    for th, ratio in (("phan_tich_toi", "16x9"), ("giay_sang", "9x16")):
        plan = {"engine": "media", "theme": th, "theme_data": get(th), "fps": 25, "scenes": scenes,
                "timeline": {"duration": 4.0 * len(names) + 1, "sentences": sents}, "brand": {}, "credits": {}}
        r = MediaRenderer(plan, ratio, scale=0.2)
        for i in range(len(names)):
            for dt in (1.0, 2.9):
                assert r.frame(4 * i + dt).mean() > 3


def test_number_parse_and_chart_rule():
    from dvt.render.media.blocks.common import num_of
    assert num_of("129.100.000 đồng") == 129100000 and num_of("12,5%") == 12.5 and num_of("14/14 xóm") == 14
    from dvt.story import kinds as K
    from dvt.story import narration as N
    txt = ("SỐ HỘ NGHÈO\nPHẦN I. CHUNG\nNăm 2022 xã có 86 hộ nghèo. Năm 2023 còn 64 hộ nghèo. "
           "Năm 2024 còn 41 hộ nghèo, và năm 2025 chỉ còn 23 hộ nghèo.")
    sc, _ = N.build_scenes(N.parse(txt), K.get("so_lieu_xu_huong"), True)
    ch = [b for s in sc for b in s.get("blocks") or [] if b["type"] == "bieu_do_cot"]
    assert ch and [it["label"] for it in ch[0]["items"]] == ["2022", "2023", "2024", "2025"]
    assert N.check_numbers(sc) == []
    sc2, _ = N.build_scenes(N.parse(txt), K.get("tong_ket"), True)
    assert not any(b["type"] == "bieu_do_cot" for s in sc2 for b in s.get("blocks") or [])
