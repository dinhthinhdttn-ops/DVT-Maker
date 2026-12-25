"""Khối hình: mỗi khối trình bày một ý (con số, danh sách, bảng, biểu đồ…). Mỗi tệp một khối, cùng giao diện:

    draw(kit, o, x, y, w, h, block, t, ta)   vẽ khối trong vùng (x, y, w, h) tại thời điểm t, khối bắt đầu hiện lúc ta
    LABEL                                     tên hiện trong giao diện
    SAMPLE                                    dữ liệu mẫu để thử

Mục trong khối có "_t": thời điểm hiện (giây), bộ dựng tính sẵn từ "at" (câu, tỉ lệ).
"""
from __future__ import annotations

import importlib

NAMES = ["so_lieu", "danh_sach", "bang", "bieu_do_cot", "bieu_do_duong", "bieu_do_tron", "xep_hang", "so_sanh",
         "quy_trinh", "nhan_qua", "uu_nhuoc", "cham_diem", "hoi_dap", "trich_dan", "dong_thoi_gian", "phong_to",
         "pheu", "so_do_quan_he", "san_dau", "ban_do"]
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
