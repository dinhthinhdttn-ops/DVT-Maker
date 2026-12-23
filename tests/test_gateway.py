"""AI Gateway với máy chủ giả: 302 rồi JSON, thử lại khi retryable, không thử lại khi không, block_reason, lỗi mạng,
models, health, và viết kịch bản, tìm nguồn qua cổng. Không gọi cổng thật, khoá chỉ là khoá giả."""
import json
import os

import httpx
import pytest

URL = "https://script.google.com/macros/s/TEST/exec"
KEY = "gw-" + "ab12" * 16          # khoá giả đúng dạng


class FakeGateway:
    """POST tới /exec trả 302 sang script.googleusercontent.com; GET ở đó trả kết quả JSON."""

    def __init__(self, answers):
        self.answers = list(answers)      # mỗi phần tử: dict trả về, hoặc Exception để giả lỗi mạng
        self.posts, self.gets, self.bodies = 0, 0, []
        self._pending = {}

    def __call__(self, req: httpx.Request):
        if req.method == "POST" and str(req.url) == URL:
            assert "api_key" not in str(req.url) and KEY not in str(req.url)
            self.posts += 1
            body = json.loads(req.content)
            self.bodies.append(body)
            ans = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
            if isinstance(ans, Exception):
                raise ans
            tok = f"t{self.posts}"
            self._pending[tok] = ans(body) if callable(ans) else ans
            return httpx.Response(302, headers={"Location": f"https://script.googleusercontent.com/macros/echo?k={tok}"})
        if req.method == "GET" and req.url.host == "script.googleusercontent.com":
            self.gets += 1
            assert not req.content
            return httpx.Response(200, json=self._pending.pop(req.url.params["k"]))
        raise AssertionError(f"lời gọi lạ: {req.method} {req.url}")


def client(fake, logs=None):
    from dvt.gemini.gateway import GatewayGemini
    waits = []
    g = GatewayGemini(URL, KEY, log=(logs.append if logs is not None else None), transport=httpx.MockTransport(fake),
                      sleep=waits.append)
    return g, waits


def gem_ok(text):
    return {"ok": True, "model": "gemini-2.5-flash", "key_id": "k01",
            "response": {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}]}}


def test_generate_follows_302_and_sends_body():
    fake = FakeGateway([gem_ok('{"a": 1}')])
    g, waits = client(fake)
    assert g.generate("", [{"text": "xin chào"}], system="hệ thống", schema=True) == {"a": 1}
    assert fake.posts == 1 and fake.gets == 1 and not waits
    b = fake.bodies[0]
    assert b["api_key"] == KEY and b["action"] == "generate" and "model" not in b
    assert b["request"]["contents"][0]["parts"][0]["text"] == "xin chào"
    assert b["request"]["systemInstruction"]["parts"][0]["text"] == "hệ thống"
    assert b["request"]["generationConfig"]["responseMimeType"] == "application/json"


def test_model_is_sent_when_chosen():
    fake = FakeGateway([gem_ok("ok")])
    g, _ = client(fake)
    assert g.generate("gemini-2.5-flash", [{"text": "x"}]) == "ok"
    assert fake.bodies[0]["model"] == "gemini-2.5-flash"


def test_retryable_then_ok():
    busy = {"ok": False, "code": 503, "error": "Cổng đang bận", "retryable": True}
    fake = FakeGateway([busy, busy, gem_ok("xong")])
    g, waits = client(fake)
    assert g.generate("", [{"text": "x"}]) == "xong"
    assert fake.posts == 3 and waits == [3.0, 6.0]


def test_retryable_gives_up_after_two_retries():
    from dvt.gemini.gateway import GatewayError
    fake = FakeGateway([{"ok": False, "code": 503, "error": "Hết khoá", "retryable": True}])
    g, waits = client(fake)
    with pytest.raises(GatewayError, match="503"):
        g.generate("", [{"text": "x"}])
    assert fake.posts == 3 and waits == [3.0, 6.0]


@pytest.mark.parametrize("code,exc", [(400, "GatewayError"), (401, "BadKey"), (429, "GatewayLimit")])
def test_not_retryable(code, exc):
    from dvt.gemini import client as C
    from dvt.gemini import gateway as GW
    fake = FakeGateway([{"ok": False, "code": code, "error": "sai", "retryable": False}])
    g, waits = client(fake)
    with pytest.raises(getattr(GW, exc, None) or getattr(C, exc)):
        g.generate("", [{"text": "x"}])
    assert fake.posts == 1 and not waits


def test_block_reason():
    from dvt.gemini.gateway import GatewayError
    fake = FakeGateway([{"ok": False, "code": 400, "error": "Nội dung bị chặn", "retryable": False,
                         "block_reason": "SAFETY"}])
    g, waits = client(fake)
    with pytest.raises(GatewayError, match="SAFETY") as e:
        g.generate("", [{"text": "x"}])
    assert e.value.block_reason == "SAFETY" and fake.posts == 1 and not waits


def test_network_error_retries_then_fails():
    from dvt.gemini.gateway import GatewayError
    fake = FakeGateway([httpx.ConnectError("mất mạng")])
    logs = []
    g, waits = client(fake, logs)
    with pytest.raises(GatewayError, match="Không kết nối được"):
        g.generate("", [{"text": "x"}])
    assert fake.posts == 3 and waits == [3.0, 6.0]
    assert not any(KEY in m for m in logs)


def test_network_error_then_ok():
    fake = FakeGateway([httpx.ReadTimeout("chậm"), gem_ok("được")])
    g, waits = client(fake)
    assert g.generate("", [{"text": "x"}]) == "được" and waits == [3.0]


def test_models_and_health():
    fake = FakeGateway([{"ok": True, "default": "gemini-2.5-flash-lite",
                         "models": [{"id": "gemini-2.5-flash-lite", "name": "Gemini 2.5 Flash-Lite"},
                                    {"id": "gemini-2.5-flash", "name": "Gemini 2.5 Flash"}]},
                        {"ok": True, "alive": 18, "enabled": 20, "total": 21}])
    g, _ = client(fake)
    ms = g.list_models()
    assert [m["id"] for m in ms] == ["gemini-2.5-flash-lite", "gemini-2.5-flash"]
    assert g.default_model == "gemini-2.5-flash-lite"
    assert g.health() == {"alive": 18, "enabled": 20, "total": 21}
    assert [b["action"] for b in fake.bodies] == ["models", "health"]


def test_streaming_shows_once():
    fake = FakeGateway([gem_ok('{"x": 2}')])
    g, _ = client(fake)
    seen = []
    g.on_text = seen.append
    assert g.generate("", [{"text": "x"}], schema=True) == {"x": 2}
    assert seen == ['{"x": 2}'] and fake.posts == 1


def test_bad_url_and_key_format():
    from dvt.gemini.gateway import GatewayError, GatewayGemini, masked, valid_key, valid_url
    with pytest.raises(GatewayError):
        GatewayGemini("http://script.google.com/macros/s/X/exec", KEY)
    assert valid_url(URL) and not valid_url("script.google.com/exec")
    assert valid_key(KEY) and not valid_key("gw-123") and not valid_key("AIza" + "x" * 35)
    assert masked(KEY) == "••••" + KEY[-4:]


def test_grounded_research_through_gateway():
    from dvt.gemini.client import grounded
    resp = {"ok": True, "response": {"candidates": [{"content": {"parts": [{"text": "VnExpress | a\nTRẠNG THÁI: x"}]},
                                                     "groundingMetadata": {"groundingChunks": [
                                                         {"web": {"uri": "https://vnexpress.net/a", "title": "a"}}]}}]}}
    fake = FakeGateway([resp])
    g, _ = client(fake)
    text, refs = grounded(g, "", "Chủ đề")
    assert "TRẠNG THÁI" in text and refs == [{"title": "a", "url": "https://vnexpress.net/a"}]
    assert fake.bodies[0]["request"]["tools"] == [{"google_search": {}}]


def test_pipeline_uses_gateway(root, monkeypatch):
    """Steps chọn AI Gateway khi Cài đặt chọn nó: viết kịch bản qua cổng, không đụng khoá Gemini."""
    from dvt import config as C
    from dvt import secure
    from dvt.gemini import gateway as GW
    from dvt.pipeline import Hooks, Steps
    from dvt.story.project import Project
    script = {"title": "T", "scenes": [{"title": "Cảnh 1", "style": "desk", "say": [
        {"display": "Ngày 12/3/2024 có 3 bị can.", "spoken": "", "sources": ["S1"], "keywords": []}],
        "main": {"type": "note", "title": "A", "lines": []}}]}
    fake = FakeGateway([gem_ok(json.dumps(script, ensure_ascii=False))])
    real = GW.GatewayGemini.__init__

    def init(self, url, key, **kw):
        kw["transport"] = httpx.MockTransport(fake)
        kw["sleep"] = lambda s: None
        real(self, url, key, **kw)
    monkeypatch.setattr(GW.GatewayGemini, "__init__", init)
    cfg = C.load()
    cfg["gemini"]["provider"] = "gateway"
    cfg["gemini"]["key_enc"] = ""
    cfg["gateway"].update({"url": URL, "key_enc": secure.encrypt(KEY), "model": ""})
    p = Project.create("Thử cổng", "case")
    p.data["topic"] = "Thử"
    p.data["sources"] = [{"id": "S1", "kind": "link", "url": "https://vnexpress.net/a", "title": "A", "outlet": "VnExpress",
                          "used": True, "text": "Nội dung bài."}]
    p.save()
    logs = []
    st = Steps(p, cfg, Hooks(log=logs.append))
    sc = st.script()
    assert len(sc["scenes"]) == 1 and fake.bodies[0]["action"] == "generate"
    assert "model" not in fake.bodies[0]
    assert not any(KEY in m for m in logs)
    assert KEY not in json.dumps(p.data, ensure_ascii=False)
    from dvt import paths
    if os.path.exists(paths.settings_file()):
        assert KEY not in open(paths.settings_file(), encoding="utf-8").read()


def test_pipeline_gateway_not_set(root):
    from dvt import config as C
    from dvt.pipeline import Hooks, Steps
    from dvt.story.project import Project
    cfg = C.load()
    cfg["gemini"]["provider"] = "gateway"
    st = Steps(Project.create("x", "case"), cfg, Hooks())
    with pytest.raises(RuntimeError, match="Chưa cài AI Gateway"):
        st.gem()


def test_settings_page_gateway(root, monkeypatch):
    """Thẻ AI: chọn AI Gateway, lưu khoá (chỉ hiện •••• và 4 ký tự cuối), mặc định vẫn là Gemini, khoá sai không lưu."""
    pytest.importorskip("PySide6.QtWidgets")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from dvt import config as C
    from dvt import secure
    from dvt.ui.main_window import MainWindow
    monkeypatch.setattr("dvt.ui.pages.settings.info", lambda *a, **k: None)
    w = MainWindow(app)
    w.show()
    w.goto("settings", {})
    app.processEvents()
    pg = w.pages["settings"]
    assert pg.provider.currentData() == "gemini" and not pg.gw_card.isVisibleTo(pg)
    pg.provider.setCurrentIndex(pg.provider.findData("gateway"))
    app.processEvents()
    assert pg.gw_card.isVisibleTo(pg) and not pg.gem_cards[0].isVisibleTo(pg)
    pg.gw_url.setText(URL)
    pg.gw_key.setText("gw-sai")
    pg.save()
    cfg = C.load()
    assert cfg["gemini"]["provider"] == "gateway" and not cfg["gateway"]["key_enc"]
    pg.gw_key.setText(KEY)
    pg.save()
    cfg = C.load()
    assert secure.decrypt(cfg["gateway"]["key_enc"]) == KEY and cfg["gateway"]["url"] == URL
    from dvt import paths
    assert KEY not in open(paths.settings_file(), encoding="utf-8").read()
    assert pg.gw_key.text() == "" and pg.gw_key.placeholderText().startswith("Đã lưu: ••••" + KEY[-4:])
    if os.environ.get("DVT_SHOT"):
        import time
        w.resize(1100, 760)
        end = time.time() + 1.0
        while time.time() < end:
            app.processEvents()
        w.grab().save(os.environ["DVT_SHOT"])
    w.close()
