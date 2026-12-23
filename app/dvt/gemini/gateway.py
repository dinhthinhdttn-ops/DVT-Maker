"""Nhà cung cấp "AI Gateway": gọi Gemini qua cổng API dùng chung của anh (Google Apps Script) bằng khóa gw-…

Cổng nhận POST JSON, khóa nằm trong body. Apps Script trả 302 sang script.googleusercontent.com: đi theo bằng GET
(httpx tự làm vậy khi follow_redirects). HTTP luôn 200, kết quả nằm ở trường "ok".

GatewayGemini có cùng giao diện với Gemini (generate, grounded, list_models…), nên phần viết kịch bản, tìm nguồn,
tóm tắt, chữ YouTube dùng y như cũ: mọi lời gọi generateContent được gửi nguyên body qua action "generate".
Cổng không stream: chỗ đang hiện chữ dần sẽ hiện kết quả một lần. Cổng không tự đổi model: không dùng model dự phòng.
"""
from __future__ import annotations

import os
import re
from typing import Callable, Optional

import httpx

from .client import BadKey, Gemini, GeminiError

KEY_RE = re.compile(r"^gw-[0-9a-f]{64}$")
RETRY_WAITS = (3.0, 6.0)          # retryable=true: thử lại tối đa 2 lần, chờ 3 giây rồi 6 giây
TIMEOUT = 120.0
MAX_FILE = 7 * 1024 * 1024


class GatewayError(GeminiError):
    def __init__(self, msg: str, code: int = 0, retryable: bool = False, block_reason: str = ""):
        super().__init__(msg)
        self.code, self.retryable, self.block_reason = code, retryable, block_reason


class GatewayLimit(GatewayError):
    """Khóa gw của phần mềm này đã dùng hết lượt trong ngày (code 429)."""


def valid_url(url: str) -> bool:
    return bool(re.match(r"^https://[^\s/?#]+/\S*$", (url or "").strip()))


def valid_key(key: str) -> bool:
    return bool(KEY_RE.match((key or "").strip()))


def masked(key: str) -> str:
    """Khóa đã lưu chỉ hiện •••• và 4 ký tự cuối."""
    return "••••" + key[-4:] if key else ""


class _NoLimit:
    """Cổng tự giới hạn lượt theo khóa gw, phía phần mềm không đếm."""

    def acquire(self, cancelled=None) -> None:
        if cancelled and cancelled():
            raise InterruptedError

    def mark_exhausted(self) -> None:
        pass


class GatewayGemini(Gemini):
    def __init__(self, url: str, key: str, log: Optional[Callable[[str], None]] = None,
                 cancelled: Optional[Callable[[], bool]] = None, transport=None,
                 sleep: Optional[Callable[[float], None]] = None):
        url, key = (url or "").strip(), (key or "").strip()
        if not valid_url(url):
            raise GatewayError("Địa chỉ cổng AI Gateway phải bắt đầu bằng https:// "
                               "(dạng https://script.google.com/macros/s/…/exec).")
        if not key:
            raise GatewayError("Chưa có khóa AI Gateway (gw-…). Anh vào Cài đặt để nhập khóa.")
        super().__init__("", _NoLimit(), retries=0, log=log, cancelled=cancelled, transport=transport)
        self.url = url
        self._gw_key = key
        self.http = httpx.Client(timeout=httpx.Timeout(TIMEOUT, connect=30.0), transport=transport,
                                 follow_redirects=True)
        self._wait = sleep or self._sleep
        self.default_model = ""

    # ---------------------------------------------------------------- gọi cổng
    def call(self, body: dict) -> dict:
        """POST một action tới cổng. Lỗi retryable thử lại 2 lần (3 giây, 6 giây); lỗi khác báo ngay."""
        payload = {"api_key": self._gw_key, **body}
        last: Optional[GatewayError] = None
        for attempt in range(len(RETRY_WAITS) + 1):
            if self.cancelled and self.cancelled():
                raise InterruptedError
            try:
                r = self.http.post(self.url, json=payload, headers={"Content-Type": "application/json"})
                try:
                    d = r.json()
                except ValueError:
                    raise GatewayError(f"Cổng trả về không phải JSON (HTTP {r.status_code}). Anh kiểm lại địa chỉ "
                                       "cổng (phải là địa chỉ Web App kết thúc bằng /exec).", r.status_code, True)
                if not isinstance(d, dict):
                    raise GatewayError("Cổng trả về dữ liệu lạ.", r.status_code, True)
            except httpx.HTTPError as e:
                last = GatewayError(f"Không kết nối được cổng AI Gateway ({e.__class__.__name__}).", 0, True)
            except GatewayError as e:
                last = e
            else:
                if d.get("ok"):
                    return d
                last = self._error(d)
                if not last.retryable:
                    raise last
            if attempt < len(RETRY_WAITS):
                self.log(f"AI Gateway: {last}; thử lại sau {RETRY_WAITS[attempt]:.0f} giây")
                self._wait(RETRY_WAITS[attempt])
        raise last or GatewayError("Cổng không trả lời.")

    @staticmethod
    def _error(d: dict) -> GatewayError:
        code = int(d.get("code") or 0)
        msg = str(d.get("error") or "lỗi không rõ")
        retry = bool(d.get("retryable"))
        block = str(d.get("block_reason") or "")
        if code == 401:
            e = BadKey("AI Gateway: khóa gw sai hoặc đã bị khóa (" + msg + ")")
            e.code, e.retryable, e.block_reason = code, False, ""
            return e  # type: ignore[return-value]
        if code == 429:
            return GatewayLimit("AI Gateway: khóa gw của DVT Maker đã dùng hết lượt hôm nay (" + msg + ")", code, False)
        if block:
            return GatewayError(f"AI Gateway: Gemini chặn hoặc trả rỗng (lý do {block}). {msg}", code, False, block)
        return GatewayError(f"AI Gateway ({code}): {msg}", code, retry)

    # ---------------------------------------------------------------- cùng giao diện với Gemini
    def _request(self, method: str, url: str, counted: bool = True, give_up_busy: int = 0, **kw) -> httpx.Response:
        m = re.search(r"/models/([^/:?]*):generateContent", url)
        if method != "POST" or not m or "json" not in kw:
            raise GatewayError("AI Gateway chỉ hỗ trợ lời gọi generateContent.")
        body = {"action": "generate", "request": kw["json"]}
        model = m.group(1).strip()
        if model:
            body["model"] = model
        d = self.call(body)
        return httpx.Response(200, json=d.get("response") or {}, request=httpx.Request("POST", self.url))

    def _stream(self, model: str, body: dict) -> Optional[str]:
        return None      # cổng không stream: hiện kết quả một lần

    def list_models(self) -> list[dict]:
        d = self.call({"action": "models"})
        self.default_model = str(d.get("default") or "")
        return [{"id": m.get("id", ""), "name": m.get("name", ""), "input": None, "output": None}
                for m in d.get("models") or [] if m.get("id")]

    def health(self) -> dict:
        d = self.call({"action": "health"})
        return {"alive": int(d.get("alive") or 0), "enabled": int(d.get("enabled") or 0),
                "total": int(d.get("total") or 0)}

    def media_part(self, path: str, mime: Optional[str] = None) -> dict:
        # body tối đa 10 MB, tệp gửi kèm dạng base64 nên chỉ nhận tệp dưới 7 MB
        if os.path.getsize(path) > MAX_FILE:
            raise GatewayError("Tệp quá lớn để gửi qua AI Gateway (tối đa khoảng 7 MB).")
        return self.part_file(path, mime)

    def upload(self, path: str, mime: Optional[str] = None) -> dict:
        raise GatewayError("AI Gateway không nhận tải tệp lớn lên; tool chỉ gửi chữ và tệp nhỏ.")
