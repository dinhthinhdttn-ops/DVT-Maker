"""Nguyên nhân và hệ quả: các nguyên nhân bên trái, mũi tên dồn về kết quả bên phải."""
from __future__ import annotations

from .. import draw as D
from .common import blend, colors, inner, item_time, text_lines
from .quy_trinh import _arrow

LABEL = "Nguyên nhân, hệ quả"
SAMPLE = {"type": "nhan_qua", "title": "VÌ SAO GIÁ TĂNG",
          "items": [{"text": "Mưa lũ mất mùa", "role": "nguyen_nhan"}, {"text": "Chi phí vận chuyển tăng",
                     "role": "nguyen_nhan"}, {"text": "Giá rau tăng 30%", "role": "ket_qua"}]}


def draw(kit, o, x, y, w, h, b, t, ta):
    items = b.get("items") or []
    r = inner(kit, o, x, y, w, h, b, t, ta)
    if len(items) < 2 or r is None:
        return
    X, Y, Wd, Hd = r
    causes = [it for it in items if it.get("role") != "ket_qua"]
    effects = [it for it in items if it.get("role") == "ket_qua"] or [causes.pop()]
    c1, c2 = colors(kit, 2)
    th = max(2, kit.px(5))
    cw = Wd * 0.4
    for j, it in enumerate(causes):
        q = t - item_time(it, ta, items.index(it), 0.8)
        if q <= 0:
            continue
        e = D.eo(q / 0.5)
        hh = Hd / len(causes)
        by = Y + hh * j + hh * 0.12
        blend(o, X, by, X + cw, by + hh * 0.76, c2, 0.5 * e)
        text_lines(kit, o, it.get("text", ""), X + cw / 2, by + hh * 0.38, cw - kit.px(20), int(kit.px(28)), e,
                   "Bold", kit.t.get("text"), 3)
    for j, it in enumerate(effects):
        q = t - item_time(it, ta, items.index(it), 0.8)
        if q <= 0:
            continue
        e = D.eo(q / 0.5)
        hh = Hd / len(effects)
        ex = X + Wd - cw
        by = Y + hh * j + hh * 0.18
        for k, ci in enumerate(causes):
            hc = Hd / len(causes)
            _arrow(o, X + cw + kit.px(8), Y + hc * (k + 0.5), ex - kit.px(8), by + hh * 0.32, c1, th, D.cl(q / 0.4))
        blend(o, ex, by, X + Wd, by + hh * 0.64, c1, 0.85 * e)
        text_lines(kit, o, it.get("text", ""), ex + cw / 2, by + hh * 0.32, cw - kit.px(20), int(kit.px(32)), e,
                   "ExtraBold", kit.t.get("text"), 3)
