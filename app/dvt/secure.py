"""Keep the Gemini API key encrypted on disk (Windows DPAPI, tied to this user account)."""
from __future__ import annotations

import base64
import os


def _dpapi(data: bytes, encrypt: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    inp = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = BLOB()
    fn = ctypes.windll.crypt32.CryptProtectData if encrypt else ctypes.windll.crypt32.CryptUnprotectData
    ok = fn(ctypes.byref(inp), None, None, None, None, 0x01, ctypes.byref(out))
    if not ok:
        raise OSError("DPAPI failed")
    res = ctypes.string_at(out.pbData, out.cbData)
    ctypes.windll.kernel32.LocalFree(out.pbData)
    return res


def encrypt(text: str) -> str:
    if not text:
        return ""
    raw = text.encode("utf-8")
    if os.name == "nt":
        return "dp:" + base64.b64encode(_dpapi(raw, True)).decode()
    key = (os.environ.get("USER", "dvt") * 8).encode()[:32]
    return "xo:" + base64.b64encode(bytes(b ^ key[i % len(key)] for i, b in enumerate(raw))).decode()


def decrypt(blob: str) -> str:
    if not blob:
        return ""
    kind, _, b = blob.partition(":")
    data = base64.b64decode(b)
    if kind == "dp":
        return _dpapi(data, False).decode("utf-8")
    key = (os.environ.get("USER", "dvt") * 8).encode()[:32]
    return bytes(x ^ key[i % len(key)] for i, x in enumerate(data)).decode("utf-8")
