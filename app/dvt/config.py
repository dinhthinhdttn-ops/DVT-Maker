"""Settings stored as JSON in the data root. Missing keys fall back to defaults."""
from __future__ import annotations

import copy
import json
import os
import threading

from . import paths

DEFAULTS: dict = {
    "ui_lang": "vi",
    "gemini": {
        "key_enc": "",
        "model_write": "",           # empty: the best model found when the key is checked
        "model_fast": "",
        "models": [],
        "rpm": 10,
        "rpd": 250,
        "retries": 5,
        "backoff": 5,
        "search": True,               # let Gemini search the web for sources (Google Search grounding)
        "provider": "gemini",         # gemini (khoá Gemini nhập trực tiếp) | gateway (cổng AI Gateway, khoá gw-…)
    },
    "gateway": {"url": "", "key_enc": "", "model": "", "models": [], "default_model": ""},
    "media": {
        "ai": "",                     # AI xem và ghép ảnh: "" theo cài đặt chung | gemini | gateway
        "privacy_ok": False,          # đã đồng ý gửi ảnh thu nhỏ cho AI
    },
    "content": {
        "engine": "desk",             # desk (Điều tra và phân tích) | media (Video thuyết minh)
        "kind": "tong_ket",
        "mode": "case",               # case (Vụ án) | analysis (Phân tích)
        "minutes": 5,                 # 3 .. 10
        "template": "",               # mix template key, empty = by mode
        "tone": "night_lamp",
        "cta": "Nếu thấy hữu ích, anh chị đăng ký kênh để xem các vụ tiếp theo.",
        "number_style": "nghin",      # nghin | ngan
        "domains": [],                # extra trusted news sites, besides the built-in list
    },
    "image": {"engine": "sdxl_turbo", "ai_fill": True, "threads": 0},
    "tts": {"engine": "vieneu_turbo", "voice": "", "ref_audio": "", "speed": 1.0, "precision": "fp32",
            "threads": 0},
    "whisper": {"enabled": True, "recheck": True},
    "video": {
        "ratios": ["16x9"],
        "shorts": False,
        "fps": 30,
        "quality": "1080",            # 1080 | 720
        "subtitles": True,
        "music": "builtin",           # builtin | none | path to a file
        "music_mood": "",             # empty = by tone
        "music_volume": 0.5,
        "sfx": True,
        "crf": 20,
        "workers": 0,                 # 0 = auto
        "lufs": -14.0,
    },
    "brand": {"channel": "", "logo": "", "logo_pos": "top_right", "intro": "", "outro": "",
              "accent": "#d7263d", "lamp": "#f2b84b"},
    "user_dict": {},                  # anh's own reading entries: word -> reading
    "custom_mixes": {},               # anh's own mix templates: key -> {label, styles}
    "output_root": "",
}

_lock = threading.Lock()


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load() -> dict:
    try:
        with open(paths.settings_file(), encoding="utf-8") as f:
            return _merge(DEFAULTS, json.load(f))
    except Exception:
        return copy.deepcopy(DEFAULTS)


def save(cfg: dict) -> None:
    with _lock:
        p = paths.settings_file()
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        os.replace(tmp, p)


def hex_rgb(h: str, default=(30, 30, 30)) -> tuple[int, int, int]:
    try:
        h = h.lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore
    except Exception:
        return default


def output_root(cfg: dict) -> str:
    r = cfg.get("output_root") or paths.videos_dir()
    os.makedirs(r, exist_ok=True)
    return r
