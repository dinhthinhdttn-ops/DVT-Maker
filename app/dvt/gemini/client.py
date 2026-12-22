"""Small Gemini REST client with limits, retries and JSON output."""
from __future__ import annotations

import base64
import json
import mimetypes
import os
import re
import time
from typing import Any, Callable, Optional

import httpx

from .limiter import DailyLimitReached, RateLimiter, next_reset

BASE = "https://generativelanguage.googleapis.com"


class GeminiError(Exception):
    pass


class BadKey(GeminiError):
    pass


class Busy(GeminiError):
    """The model kept answering 'overloaded' (500/503/504) or timing out; another model may answer."""


class ModelDayLimit(Busy):
    """This model's daily quota is used up; other models have their own quota."""


class Gemini:
    def __init__(self, api_key: str, limiter: RateLimiter, retries: int = 5, backoff: float = 5.0,
                 timeout: float = 360.0, log: Optional[Callable[[str], None]] = None,
                 cancelled: Optional[Callable[[], bool]] = None, transport=None):
        self.key = api_key.strip()
        self.limiter = limiter
        self.retries = max(0, int(retries))
        self.backoff = max(0.5, float(backoff))
        self.log = log or (lambda m: None)
        self.cancelled = cancelled
        # a long script can take a few minutes to write when the model is busy
        self.http = httpx.Client(timeout=httpx.Timeout(timeout, connect=30.0), transport=transport)
        self.fallbacks: list[str] = []      # other models to try when one stays busy (set by the pipeline)
        self.on_text: Optional[Callable[[str], None]] = None   # set: answers stream in, called with text so far
        self.spent: set[str] = set()        # models whose daily quota ran out today (skipped until restart)

    # ---------------------------------------------------------------- basics
    def _headers(self) -> dict:
        return {"x-goog-api-key": self.key, "Content-Type": "application/json"}

    def _sleep(self, sec: float) -> None:
        end = time.time() + sec
        while time.time() < end:
            if self.cancelled and self.cancelled():
                raise InterruptedError
            time.sleep(min(0.5, end - time.time()))

    def _request(self, method: str, url: str, counted: bool = True, give_up_busy: int = 0,
                 **kw) -> httpx.Response:
        """give_up_busy > 0: after that many busy answers (500/503/504 or a timeout) raise Busy, so the caller
        can ask another model instead of waiting minutes for this one."""
        attempt = busy = 0
        while True:
            if counted:
                self.limiter.acquire(self.cancelled)
            err = None
            try:
                r = self.http.request(method, url, headers={**self._headers(), **kw.pop("headers", {})}, **kw)
            except httpx.HTTPError as e:
                r, err = None, f"network: {e!r}"
            if r is not None:
                if r.status_code < 400:
                    return r
                body = r.text[:2000]
                if r.status_code in (400, 401, 403) and re.search(r"API_KEY_INVALID|API key not valid|PERMISSION_DENIED|API_KEY", body):
                    raise BadKey(body)
                if r.status_code == 429 and re.search(r"PerDay|per day|RequestsPerDay|daily", body, re.I):
                    lim = re.search(r'"quotaValue"\s*:\s*"?(\d+)', body)
                    what = f"hết {lim.group(1)} lượt/ngày" if lim else "hết lượt trong ngày"
                    if give_up_busy:          # another model can still answer today
                        raise ModelDayLimit(what)
                    self.log(f"Gemini: {what} ({url.rsplit('/', 1)[-1].split(':')[0]})")
                    self.limiter.mark_exhausted()
                    raise DailyLimitReached(next_reset())
                if r.status_code in (400, 404) and "not found" in body.lower():
                    raise GeminiError(f"{r.status_code}: {body}")
                if r.status_code == 400:
                    raise GeminiError(f"400: {body}")
                err = f"HTTP {r.status_code}: {body[:300]}"
            if (r is None and "Timeout" in (err or "")) or (r is not None and r.status_code in (500, 503, 504)):
                busy += 1
                if give_up_busy and busy >= give_up_busy:
                    raise Busy(err or "busy")
            if attempt >= self.retries:
                raise GeminiError(err or "unknown error")
            wait = min(self.backoff * (2 ** attempt), 120.0)
            if r is not None and r.headers.get("retry-after"):
                try:
                    wait = max(wait, float(r.headers["retry-after"]))
                except ValueError:
                    pass
            self.log(f"Gemini lỗi ({err}); thử lại sau {wait:.0f}s ({attempt + 1}/{self.retries})")
            self._sleep(wait)
            attempt += 1

    # ---------------------------------------------------------------- models
    def list_models(self) -> list[dict]:
        out, token = [], None
        while True:
            params = {"pageSize": 200}
            if token:
                params["pageToken"] = token
            r = self._request("GET", f"{BASE}/v1beta/models", counted=False, params=params)
            d = r.json()
            for m in d.get("models", []):
                if "generateContent" in m.get("supportedGenerationMethods", []):
                    out.append({"id": m["name"].split("/", 1)[-1], "name": m.get("displayName", ""),
                                "input": m.get("inputTokenLimit"), "output": m.get("outputTokenLimit")})
            token = d.get("nextPageToken")
            if not token:
                break
        return out

    # ---------------------------------------------------------------- content
    @staticmethod
    def part_text(t: str) -> dict:
        return {"text": t}

    @staticmethod
    def part_file(path: str, mime: Optional[str] = None) -> dict:
        mime = mime or mimetypes.guess_type(path)[0] or "application/octet-stream"
        data = base64.b64encode(open(path, "rb").read()).decode()
        return {"inline_data": {"mime_type": mime, "data": data}}

    @staticmethod
    def part_bytes(data: bytes, mime: str) -> dict:
        return {"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode()}}

    def upload(self, path: str, mime: Optional[str] = None) -> dict:
        """Files API upload for large media; returns a file_data part."""
        mime = mime or mimetypes.guess_type(path)[0] or "application/octet-stream"
        size = os.path.getsize(path)
        r = self._request("POST", f"{BASE}/upload/v1beta/files", counted=False,
                          headers={"X-Goog-Upload-Protocol": "resumable", "X-Goog-Upload-Command": "start",
                                   "X-Goog-Upload-Header-Content-Length": str(size),
                                   "X-Goog-Upload-Header-Content-Type": mime},
                          json={"file": {"display_name": os.path.basename(path)}})
        up = r.headers.get("x-goog-upload-url")
        if not up:
            raise GeminiError("upload url missing")
        with open(path, "rb") as f:
            r = self.http.post(up, headers={"Content-Length": str(size), "X-Goog-Upload-Offset": "0",
                                            "X-Goog-Upload-Command": "upload, finalize"}, content=f.read())
        if r.status_code >= 400:
            raise GeminiError("upload failed: " + r.text[:300])
        info = r.json()["file"]
        name = info["name"]
        for _ in range(120):
            if info.get("state") in (None, "ACTIVE"):
                break
            if info.get("state") == "FAILED":
                raise GeminiError("file processing failed")
            self._sleep(2)
            info = self._request("GET", f"{BASE}/v1beta/{name}", counted=False).json()
        return {"file_data": {"mime_type": mime, "file_uri": info["uri"]}, "_name": name}

    def delete_file(self, part: dict) -> None:
        name = part.get("_name")
        if name:
            try:
                self.http.delete(f"{BASE}/v1beta/{name}", headers=self._headers())
            except Exception:
                pass

    def media_part(self, path: str, mime: Optional[str] = None) -> dict:
        if os.path.getsize(path) < 14 * 1024 * 1024:
            return self.part_file(path, mime)
        return self.upload(path, mime)

    def generate(self, model: str, parts: list[dict], system: str = "", schema: Optional[dict] = None,
                 temperature: float = 0.7, max_tokens: int = 32768) -> Any:
        """Ask the model; when it stays busy, ask the fallback models in turn (the last one gets every retry)."""
        chain = [model] + [m for m in self.fallbacks if m and m != model]
        chain = [m for m in chain if m not in self.spent] or chain[-1:]
        for i, m in enumerate(chain):
            try:
                return self._generate(m, parts, system, schema, temperature, max_tokens,
                                      give_up_busy=2 if i < len(chain) - 1 else 0)
            except ModelDayLimit as e:
                self.spent.add(m)
                self.log(f"Gemini {m}: {e}, chuyển sang {chain[i + 1]}")
            except Busy as e:
                self.log(f"Gemini {m} đang quá tải ({str(e)[:80]}), chuyển sang {chain[i + 1]}")
        raise GeminiError("no model answered")

    def _generate(self, model: str, parts: list[dict], system: str, schema: Optional[dict], temperature: float,
                  max_tokens: int, give_up_busy: int = 0) -> Any:
        body: dict = {"contents": [{"role": "user", "parts": [{k: v for k, v in p.items() if not k.startswith("_")} for p in parts]}],
                      "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens}}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        if schema is not None:
            body["generationConfig"]["responseMimeType"] = "application/json"
            if isinstance(schema, dict) and schema:
                body["generationConfig"]["responseSchema"] = schema
        last = None
        for _ in range(3):   # malformed JSON / empty answer: ask again (each attempt is counted)
            text = self._stream(model, body) if self.on_text else None
            d: dict = {}
            if text is None:
                r = self._request("POST", f"{BASE}/v1beta/models/{model}:generateContent", json=body,
                                  give_up_busy=give_up_busy)
                d = r.json()
                text = ""
                for c in d.get("candidates", []):
                    for p in c.get("content", {}).get("parts", []):
                        if "text" in p and not p.get("thought"):
                            text += p["text"]
                if text and self.on_text:
                    self.on_text(text)
            if not text:
                last = GeminiError("empty answer: " + json.dumps(d.get("promptFeedback", d))[:300])
                continue
            if schema is None:
                return text
            try:
                return parse_json(text)
            except ValueError as e:
                last = GeminiError(f"bad JSON: {e}")
        raise last or GeminiError("no answer")

    def _stream(self, model: str, body: dict) -> Optional[str]:
        """Ask with streamGenerateContent so the text can be shown while it is written. Returns the whole text,
        or None when streaming did not work (any error): the caller then asks the normal way, which has the
        retries, the busy handling and the daily-limit messages."""
        try:
            self.limiter.acquire(self.cancelled)
            text, last_emit = "", 0.0
            with self.http.stream("POST", f"{BASE}/v1beta/models/{model}:streamGenerateContent",
                                  params={"alt": "sse"}, headers=self._headers(), json=body) as r:
                if r.status_code >= 400:
                    r.read()
                    if r.status_code in (400, 401, 403) and re.search(r"API_KEY_INVALID|API key not valid",
                                                                       r.text[:2000]):
                        raise BadKey(r.text[:2000])
                    return None
                for line in r.iter_lines():
                    if self.cancelled and self.cancelled():
                        raise InterruptedError
                    if not line.startswith("data:"):
                        continue
                    try:
                        chunk = json.loads(line[5:].strip())
                    except ValueError:
                        continue
                    for c in chunk.get("candidates", []):
                        for p in c.get("content", {}).get("parts", []):
                            if "text" in p and not p.get("thought"):
                                text += p["text"]
                    now = time.time()
                    if self.on_text and now - last_emit > 0.25:
                        last_emit = now
                        self.on_text(text)
            if self.on_text:
                self.on_text(text)
            return text or None
        except (BadKey, InterruptedError, DailyLimitReached):
            raise
        except Exception as e:  # noqa: BLE001
            self.log(f"Gemini: không xem trực tiếp được ({e.__class__.__name__}), chờ trả lời đủ")
            return None


def grounded(gem: "Gemini", model: str, prompt: str, system: str = "", temperature: float = 0.3,
             max_tokens: int = 16384) -> tuple[str, list[dict]]:
    """Hỏi Gemini có bật Google Search. Trả về (văn bản, [{title, url}] các trang Gemini đã dựa vào)."""
    body: dict = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                  "tools": [{"google_search": {}}],
                  "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens}}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    chain = [model] + [m for m in gem.fallbacks if m and m != model]
    last: Exception = GeminiError("no answer")
    for i, m in enumerate(chain):
        try:
            r = gem._request("POST", f"{BASE}/v1beta/models/{m}:generateContent", json=body,
                             give_up_busy=2 if i < len(chain) - 1 else 0)
        except Busy as e:
            last = e
            continue
        d = r.json()
        text, refs = "", []
        for c in d.get("candidates", []):
            for p in c.get("content", {}).get("parts", []):
                if "text" in p and not p.get("thought"):
                    text += p["text"]
            gm = c.get("groundingMetadata") or {}
            for ch in gm.get("groundingChunks", []):
                web = ch.get("web") or {}
                if web.get("uri"):
                    refs.append({"title": web.get("title", ""), "url": web["uri"]})
        if text:
            return text, refs
        last = GeminiError("empty answer")
    raise last


def parse_json(text: str) -> Any:
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        m = re.search(r"[\[{].*[\]}]", t, re.S)
        if m:
            return json.loads(m.group(0))
        raise ValueError(t[:200])
