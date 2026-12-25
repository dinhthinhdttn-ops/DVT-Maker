"""Mẫu giao diện của Video thuyết minh: màu, phông, khung ảnh, bảng nền, nền động, chuyển cảnh, nhạc.

Mỗi mẫu là một theme.json (trong assets/themes/<tên>/ hoặc thư mục mẫu riêng của anh). Nền và hoa văn vẽ bằng
mã từ thông số trong theme.json, không dùng ảnh có bản quyền, không đóng sẵn huy hiệu của tổ chức nào.
"""
from __future__ import annotations

import copy
import json
import os

GOLD = [[0, "#b0701c"], [0.18, "#ffeca0"], [0.36, "#d69834"], [0.55, "#fff4be"], [0.75, "#be7a22"],
        [1, "#fad678"]]

BASE = {
    "name": "", "label": "", "version": 1, "dark": True,
    "bg": {"kind": "gradient", "c1": "#1b2230", "c2": "#0b0f17", "motif": "none", "motif_color": "#ffffff",
           "motif_alpha": 0.1, "vignette": 0.35, "drift": 1.0},
    "particles": {"on": False, "color": "#ffdc82", "k": 0.7, "n": 50},
    "accent": "#ffd36a", "accent2": "#e8a630", "metal": GOLD,
    "text": "#ffffff", "muted": "#d8d8d8", "label": "#ffffff",
    "number": {"grad": ["#fff0aa", "#ffc434"]},
    "panel": {"c1": "#1e2636", "c2": "#121722", "alpha": 0.92, "border": "accent", "border_w": 3, "radius": 14,
              "inner": True, "title_bg": "accent", "title_fg": "#1b1b1b", "highlight": "#ffb44a"},
    "frame": {"style": "thin", "width": 12, "color": "#ffffff"},
    "title": {"style": "pill", "bg": "accent", "fg": "#1b1b1b", "text": "#ffffff", "shadow": 0.6},
    "ribbon": {"style": "hex", "c1": "#c4141a", "c2": "#680006", "fg": "accent"},
    "font": {"head": "montserrat", "body": "montserrat"},
    "transitions": {"part": "sang", "normal": "mo", "dur": 0.7, "photo": ["lat", "mo", "truot", "mo", "sang", "mo"]},
    "move": 0.075, "music": "trang_trong", "subtitles": False,
    "subtitle": {"bg": "#000000", "fg": "#ffffff", "alpha": 0.55},
}

BUILTIN = {
    "do_vang": {
        "label": "Đỏ vàng", "hint": "Nền đỏ, khung vàng, hoa sen. Hợp tổng kết, đại hội.",
        "bg": {"kind": "radial", "c1": "#b10f16", "c2": "#4a0004", "motif": "sen", "motif_color": "#ffcf62",
               "motif_alpha": 0.2, "vignette": 0.45},
        "particles": {"on": True, "color": "#ffdc82", "k": 0.75, "n": 60},
        "panel": {"c1": "#960a10", "c2": "#4e0005", "alpha": 0.93, "border": "metal", "border_w": 4, "radius": 14,
                  "inner": True, "title_bg": "metal", "title_fg": "#96060c", "highlight": "#ff9a2a"},
        "frame": {"style": "gold", "width": 17},
        "title": {"style": "pill", "bg": "metal", "fg": "#a0080c", "text": "#ffffff", "shadow": 0.75},
        "ribbon": {"style": "hex", "c1": "#c4141a", "c2": "#680006", "fg": "accent"},
        "transitions": {"part": "sang", "normal": "mo", "dur": 0.7,
                        "photo": ["lat", "mo", "truot", "mo", "sang", "mo"]},
        "music": "trang_trong", "subtitles": False,
    },
    "xanh_que": {
        "label": "Xanh quê", "hint": "Xanh lá, đồng lúa, đồi chè. Hợp nông thôn mới, HTX, giới thiệu địa phương.",
        "bg": {"kind": "linear", "c1": "#2f7d3a", "c2": "#0f3a1a", "motif": "doi", "motif_color": "#c8f08a",
               "motif_alpha": 0.22, "vignette": 0.35},
        "particles": {"on": True, "color": "#f4ffc8", "k": 0.45, "n": 40},
        "accent": "#f6d65a", "accent2": "#a7d65a",
        "metal": [[0, "#9a7b16"], [0.3, "#fff1a8"], [0.6, "#d6b23a"], [1, "#f8e27a"]],
        "number": {"grad": ["#fffbd0", "#f2d24a"]},
        "panel": {"c1": "#215c2c", "c2": "#0e3416", "alpha": 0.92, "border": "metal", "border_w": 3, "radius": 18,
                  "inner": True, "title_bg": "metal", "title_fg": "#1f4a14", "highlight": "#b9e65e"},
        "frame": {"style": "round", "width": 10, "color": "#f6f3d8"},
        "title": {"style": "pill", "bg": "metal", "fg": "#1f4a14", "text": "#ffffff", "shadow": 0.7},
        "ribbon": {"style": "hex", "c1": "#2f8a3a", "c2": "#124a1c", "fg": "accent"},
        "transitions": {"part": "truot", "normal": "mo", "dur": 0.75, "photo": ["mo", "truot", "mo", "mo"]},
        "music": "tuoi_sang", "subtitles": False,
    },
    "doanh_nghiep": {
        "label": "Doanh nghiệp", "hint": "Trắng và xanh đậm, gọn, nhiều khoảng trống. Hợp báo cáo, kinh doanh.",
        "dark": False,
        "bg": {"kind": "linear", "c1": "#f5f7fb", "c2": "#dfe6f1", "motif": "goc", "motif_color": "#0f2c5c",
               "motif_alpha": 0.08, "vignette": 0.0},
        "accent": "#1f5fd1", "accent2": "#0f2c5c", "metal": [[0, "#1f5fd1"], [1, "#0f2c5c"]],
        "text": "#0f2c5c", "muted": "#47546b", "label": "#334155",
        "number": {"color": "#1f5fd1", "grad": None},
        "panel": {"c1": "#ffffff", "c2": "#ffffff", "alpha": 0.97, "border": None, "border_w": 0, "radius": 16,
                  "inner": False, "title_bg": "#0f2c5c", "title_fg": "#ffffff", "highlight": "#e3ecff",
                  "shadow": 0.25},
        "frame": {"style": "round", "width": 0, "color": "#ffffff"},
        "title": {"style": "bar", "bg": "#0f2c5c", "fg": "#ffffff", "text": "#0f2c5c", "shadow": 0.0},
        "ribbon": {"style": "bar", "c1": "#0f2c5c", "c2": "#0f2c5c", "fg": "#ffffff"},
        "transitions": {"part": "truot", "normal": "mo", "dur": 0.6, "photo": ["mo", "truot"]},
        "music": "news", "subtitles": True,
        "subtitle": {"bg": "#0f2c5c", "fg": "#ffffff", "alpha": 0.85},
    },
    "phan_tich_toi": {
        "label": "Phân tích tối", "hint": "Nền tối, một màu nhấn, biểu đồ nổi. Hợp số liệu, công nghệ, YouTube.",
        "bg": {"kind": "radial", "c1": "#16202e", "c2": "#05080d", "motif": "luoi", "motif_color": "#3ad1c0",
               "motif_alpha": 0.07, "vignette": 0.5},
        "particles": {"on": False},
        "accent": "#3ad1c0", "accent2": "#ff7a59", "metal": [[0, "#3ad1c0"], [1, "#1e8f86"]],
        "number": {"color": "#3ad1c0", "grad": None},
        "panel": {"c1": "#121c28", "c2": "#0b121b", "alpha": 0.9, "border": "accent", "border_w": 2, "radius": 12,
                  "inner": False, "title_bg": "accent", "title_fg": "#06131a", "highlight": "#1d4d54"},
        "frame": {"style": "thin", "width": 3, "color": "#3ad1c0"},
        "title": {"style": "bar", "bg": "accent", "fg": "#06131a", "text": "#ffffff", "shadow": 0.5},
        "ribbon": {"style": "bar", "c1": "#0f1a26", "c2": "#0f1a26", "fg": "accent"},
        "transitions": {"part": "truot", "normal": "mo", "dur": 0.55, "photo": ["mo", "truot"]},
        "music": "news", "subtitles": True,
    },
    "giay_sang": {
        "label": "Giấy sáng", "hint": "Nền giấy, nét vẽ, trang vở. Hợp giải thích, giáo dục, hướng dẫn.",
        "dark": False,
        "bg": {"kind": "paper", "c1": "#f7f1e3", "c2": "#efe5cf", "motif": "vo", "motif_color": "#7aa7d6",
               "motif_alpha": 0.25, "vignette": 0.15},
        "accent": "#e0553d", "accent2": "#2f6db3", "metal": [[0, "#e0553d"], [1, "#c23f2a"]],
        "text": "#2b2b2b", "muted": "#5a5246", "label": "#3a342b",
        "number": {"color": "#e0553d", "grad": None},
        "panel": {"c1": "#fffdf6", "c2": "#fbf5e6", "alpha": 0.96, "border": "#2b2b2b", "border_w": 3, "radius": 6,
                  "inner": False, "title_bg": "#2f6db3", "title_fg": "#ffffff", "highlight": "#fde7a8",
                  "sketch": True},
        "frame": {"style": "paper", "width": 14, "color": "#ffffff"},
        "title": {"style": "plain", "bg": "#2f6db3", "fg": "#ffffff", "text": "#2b2b2b", "shadow": 0.0,
                  "family": "hand"},
        "ribbon": {"style": "bar", "c1": "#2f6db3", "c2": "#2f6db3", "fg": "#ffffff"},
        "font": {"head": "montserrat", "body": "montserrat", "hand": "hand"},
        "transitions": {"part": "lat", "normal": "mo", "dur": 0.65, "photo": ["mo", "lat", "mo"]},
        "music": "tuoi_sang", "subtitles": True,
        "subtitle": {"bg": "#2b2b2b", "fg": "#ffffff", "alpha": 0.75},
    },
    "tri_an": {
        "label": "Tri ân", "hint": "Tối ấm, ánh nến, chuyển chậm. Hợp tưởng niệm, kỷ niệm.",
        "bg": {"kind": "radial", "c1": "#3a2412", "c2": "#0c0704", "motif": "nen", "motif_color": "#ffb85a",
               "motif_alpha": 0.35, "vignette": 0.6, "drift": 0.6},
        "particles": {"on": True, "color": "#ffc070", "k": 0.5, "n": 35},
        "accent": "#f2c27a", "accent2": "#c98a3a",
        "metal": [[0, "#8a5a24"], [0.4, "#f8dfae"], [0.7, "#c98a3a"], [1, "#f2c27a"]],
        "number": {"grad": ["#fff1d4", "#f2c27a"]},
        "panel": {"c1": "#2a1a10", "c2": "#140c06", "alpha": 0.88, "border": "metal", "border_w": 2, "radius": 10,
                  "inner": True, "title_bg": "metal", "title_fg": "#2a1a10", "highlight": "#5a3a1c"},
        "frame": {"style": "thin", "width": 6, "color": "#f2c27a"},
        "title": {"style": "plain", "bg": "metal", "fg": "#2a1a10", "text": "#f8e6c8", "shadow": 0.8,
                  "family": "lora"},
        "ribbon": {"style": "bar", "c1": "#2a1a10", "c2": "#140c06", "fg": "accent"},
        "font": {"head": "lora", "body": "montserrat"},
        "transitions": {"part": "mo", "normal": "mo", "dur": 1.2, "photo": ["mo"]},
        "move": 0.05, "music": "sad", "subtitles": False,
    },
}
ORDER = ["do_vang", "xanh_que", "doanh_nghiep", "phan_tich_toi", "giay_sang", "tri_an"]


def merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def user_dir() -> str:
    from ... import paths
    d = os.path.join(paths.data_root(), "themes")
    os.makedirs(d, exist_ok=True)
    return d


def _from_disk() -> dict:
    out = {}
    dirs = []
    try:
        from ... import paths
        dirs.append(paths.asset_path("themes"))
    except Exception:  # noqa: BLE001
        pass
    try:
        dirs.append(user_dir())
    except Exception:  # noqa: BLE001
        pass
    for d in dirs:
        if not os.path.isdir(d):
            continue
        for name in sorted(os.listdir(d)):
            f = os.path.join(d, name, "theme.json") if os.path.isdir(os.path.join(d, name)) else (
                os.path.join(d, name) if name.endswith(".json") else "")
            if f and os.path.exists(f):
                try:
                    t = json.load(open(f, encoding="utf-8"))
                    key = t.get("name") or os.path.splitext(name)[0]
                    t["name"] = key
                    t["custom"] = d != dirs[0] if len(dirs) > 1 else False
                    out[key] = t
                except (OSError, ValueError):
                    continue
    return out


def all_themes() -> dict:
    out = {k: merge(BASE, dict(v, name=k)) for k, v in BUILTIN.items()}
    for k, v in _from_disk().items():
        base = out.get(v.get("base") or "", BASE) if v.get("base") else out.get(k, BASE)
        out[k] = merge(base, v)
    return out


def order() -> list[str]:
    t = all_themes()
    return ORDER + sorted(k for k in t if k not in ORDER)


def get(name: str) -> dict:
    t = all_themes()
    return t.get(name) or t["do_vang"]


def resolve(data: dict | None, name: str = "") -> dict:
    """Mẫu dùng khi dựng: theme_data trong plan (đã gộp sẵn) hoặc mẫu theo tên."""
    if data:
        return merge(BASE, data)
    return get(name)


def save_custom(key: str, label: str, base: str, changes: dict) -> str:
    """Lưu một mẫu riêng (đợt 4): chỉ ghi phần khác với mẫu gốc."""
    import re
    key = re.sub(r"[^a-z0-9_]+", "_", key.lower()).strip("_") or "mau_rieng"
    t = {"name": key, "label": label, "base": base, **changes}
    p = os.path.join(user_dir(), key + ".json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(t, f, ensure_ascii=False, indent=1)
    return key


def color(theme: dict, v, default="#ffffff"):
    """'accent' và 'accent2' chỉ tới màu của mẫu."""
    if v in ("accent", "accent2", "text", "muted", "label"):
        return theme.get(v, default)
    return v or default
