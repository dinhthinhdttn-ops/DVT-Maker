"""Khối hình: mỗi khối trình bày một ý (con số, danh sách, bảng, biểu đồ…). Mỗi tệp một khối, cùng giao diện:

    draw(kit, o, x, y, w, h, block, t, ta)   vẽ khối trong vùng (x, y, w, h) tại thời điểm t, khối bắt đầu hiện lúc ta
    LABEL                                     tên hiện trong giao diện
    SAMPLE                                    dữ liệu mẫu để thử

Mục trong khối có "_t": thời điểm hiện (giây), bộ dựng tính sẵn từ "at" (câu, tỉ lệ).
"""
from __future__ import annotations

import importlib

NAMES = ["so_lieu", "danh_sach", "bang"]
_mods: dict = {}


def get(name: str):
    if name not in _mods:
        try:
            _mods[name] = importlib.import_module(f"{__name__}.{name}")
        except ImportError:
            _mods[name] = None
    return _mods[name]


def available() -> list[str]:
    return [n for n in NAMES if get(n) is not None and not getattr(get(n), "HIDDEN", False)]


def label(name: str) -> str:
    m = get(name)
    return getattr(m, "LABEL", name) if m else name


def draw(kit, o, x, y, w, h, block, t, ta):
    m = get(block.get("type", ""))
    if m is None:
        return
    m.draw(kit, o, int(x), int(y), int(w), int(h), block, t, ta)
