"""Bản 0.2.0: phụ đề cân dòng, trần bitrate, đoạn mở/kết kênh, ngày đăng bài, chữ Gemini hiện dần, mẫu phối riêng,
nhắc ảnh báo, đổi thứ tự cảnh không phải đọc lại giọng."""
import json
import os
import subprocess

import httpx
import pytest


def test_subs_no_orphan():
    from dvt.render.scene import split_for_subs
    t = "Ngày 25/2/2003, TAND TP.HCM xét xử 155 bị cáo, cảnh 0."
    parts = split_for_subs(t, 0, 10, 44)
    assert all(len(p[0].split()) >= 3 for p in parts)
    assert " ".join(p[0] for p in parts) == t
    assert abs(parts[-1][2] - 10) < 1e-6


def test_rate_cap():
    from dvt.render.video import rate_cap
    a = rate_cap(1920, 1080, 30)
    assert a[0] == "-maxrate" and 9000 <= int(a[1][:-1]) <= 12000


def _clip(path, sec, size="640x360", audio=True):
    from dvt.render.video import ffmpeg_bin
    args = [ffmpeg_bin(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc=size={size}:rate=30:d={sec}"]
    if audio:
        args += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={sec}"]
    args += ["-c:v", "libx264", "-pix_fmt", "yuv420p"] + (["-c:a", "aac"] if audio else []) + ["-shortest", path]
    subprocess.run(args, check=True)


def test_bookends(tmp_path):
    from dvt.render.video import add_bookends, probe_duration
    main, intro, outro = (str(tmp_path / n) for n in ("m.mp4", "i.mp4", "o.mp4"))
    _clip(main, 3, "640x360")
    _clip(intro, 1.5, "480x480", audio=False)      # khác tỷ lệ, không có tiếng
    _clip(outro, 2, "1280x720")
    out = str(tmp_path / "out.mp4")
    d = add_bookends(main, intro, outro, out, 640, 360, 30)
    assert abs(d - 1.5) < 0.1
    assert abs(probe_duration(out) - 6.5) < 0.3


def test_published_date():
    from dvt import importers as I
    assert I.published_date('<meta property="article:published_time" content="2003-02-25T08:00:00+07:00">') == "25/02/2003"
    assert I.published_date('{"datePublished":"2024-12-01T10:00:00"}') == "01/12/2024"
    assert I.published_date("<p>không có</p>") == ""
    assert "Chrome" in I.BROWSER_HEADERS["User-Agent"]


def test_readable_partial():
    from dvt.ui.common import readable_partial
    t = '{"title": "Vụ án", "scenes": [{"title":"Mở hồ sơ","say":[{"display":"Câu một","spoken":"x"},{"display":"Câu h'
    out = readable_partial(t)
    assert "■ Mở hồ sơ" in out and "Câu một" in out and out.endswith("Câu h")


def _sse(chunks):
    return "".join("data: " + json.dumps({"candidates": [{"content": {"parts": [{"text": c}]}}]}) + "\r\n\r\n"
                   for c in chunks).encode()


def test_gemini_stream(tmp_path):
    from dvt.gemini.client import Gemini
    from dvt.gemini.limiter import RateLimiter

    def handler(req):
        if ":streamGenerateContent" in str(req.url):
            assert req.url.params.get("alt") == "sse"
            return httpx.Response(200, content=_sse(['{"a": ', '"xin ', 'chào"}']),
                                  headers={"content-type": "text/event-stream"})
        raise AssertionError("không được gọi đường thường")
    g = Gemini("k", RateLimiter(str(tmp_path / "u.json"), 100, 100), transport=httpx.MockTransport(handler))
    seen = []
    g.on_text = seen.append
    assert g.generate("m", [{"text": "x"}], schema=True) == {"a": "xin chào"}
    assert seen and seen[-1] == '{"a": "xin chào"}'


def test_gemini_stream_falls_back(tmp_path):
    from dvt.gemini.client import Gemini
    from dvt.gemini.limiter import RateLimiter

    def handler(req):
        if ":streamGenerateContent" in str(req.url):
            return httpx.Response(404, text="stream not supported")
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"ok": 1}'}]}}]})
    g = Gemini("k", RateLimiter(str(tmp_path / "u.json"), 100, 100), transport=httpx.MockTransport(handler))
    seen = []
    g.on_text = seen.append
    assert g.generate("m", [{"text": "x"}], schema=True) == {"ok": 1}
    assert seen == ['{"ok": 1}']


def test_custom_mix():
    from dvt.story import ai
    from dvt.story import styles as S
    S.register_custom_mixes({"custom_mixes": {"my_kt": {"label": "Kinh tế ngầm", "styles": ["map", "screen", "xx"]}}})
    try:
        assert S.MIXES["my_kt"]["styles"] == ["map", "screen"] and "my_kt" in S.MIX_ORDER
        assert "Kinh tế ngầm" in ai.scene_guide("my_kt")
        assert S.mix_key_for("Vụ án Kinh tế") == "my_vu_an_kinh_te"
    finally:
        S.register_custom_mixes({})
    assert "my_kt" not in S.MIXES and len(S.MIX_ORDER) == len(S.BUILTIN_MIXES)


def test_photo_warnings():
    from dvt.story import styles as S
    assert S.photo_warnings("Báo Tuổi Trẻ", "", "")
    assert S.photo_warnings("", "https://vnexpress.net/a.jpg", "")
    assert S.photo_warnings("Ảnh tự chụp", "", "")== []
    assert S.photo_warnings("", "", "ảnh nạn nhân tại hiện trường")


def test_reorder_reuses_voice(root):
    from test_pipeline import make
    p, cfg, st = make(root, 3)
    st.voice()
    before = {f: os.path.getmtime(os.path.join(p.sub("voice"), f)) for f in os.listdir(p.sub("voice"))
              if f.endswith(".wav") and f != "voice.wav"}
    sc = p.scenes.pop(0)
    p.scenes.insert(2, sc)
    p.scenes[1]["say"][0]["pause"] = 1.5     # kéo dài cảnh trước đó
    p.save()
    tl = st.voice()
    after = {f: os.path.getmtime(os.path.join(p.sub("voice"), f)) for f in before}
    assert before == after                    # không đọc lại câu nào
    assert tl["sentences"][0]["text"] == p.sentences()[0]["display"]
    st.draft("16x9")


def test_export_without_voice_is_clear(root):
    from dvt import config as C
    from dvt import exports
    from dvt.story.project import Project
    p = Project.create("Thử", "case")
    with pytest.raises(RuntimeError, match="Chưa có giọng đọc"):
        exports.export_all(p, C.load(), str(root))
