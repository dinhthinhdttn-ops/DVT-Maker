"""Biểu đồ tròn (vành khuyên): mỗi phần quét ra khi được đọc, chú thích bên cạnh."""
from __future__ import annotations

import cv2

from .. import draw as D
from .common import colors, inner, item_time, num_of, shape, text_lines

LABEL = "Biểu đồ tròn"
SAMPLE = {"type": "bieu_do_tron", "title": "CƠ CẤU KINH TẾ",
          "items": [{"label": "Nông nghiệp", "value": "45%"}, {"label": "Công nghiệp", "value": "30%"},
                    {"label": "Dịch vụ", "value": "25%"}]}


def draw(kit, o, x, y, w, h, b, t, ta):
    items = [it for it in b.get("items") or [] if num_of(it.get("value")) is not None]
    r = inner(kit, o, x, y, w, h, b, t, ta)
    if not items or r is None:
        return
    X, Y, Wd, Hd = r
    vals = [max(0.0, num_of(it["value"])) for it in items]
    tot = sum(vals) or 1
    side = Wd > Hd * 1.3
    R = int(min(Hd, Wd * (0.5 if side else 1)) * 0.42)
    cx, cy = (X + R + kit.px(20), Y + Hd / 2) if side else (X + Wd / 2, Y + R + kit.px(10))
    cols = colors(kit, len(items))
    a0 = -90.0
    th = max(6, int(R * 0.42))
    for j, it in enumerate(items):
        q = t - item_time(it, ta, j, 0.6)
        sweep = 360 * vals[j] / tot
        if q > 0:
            u = D.eo(q / 0.9)
            s0, s1 = a0, a0 + sweep * u
            shape(o, lambda m, x0, y0, s0=s0, s1=s1: cv2.ellipse(
                m, (int((cx - x0) * 4), int((cy - y0) * 4)), (int((R - th / 2) * 4),) * 2, 0, s0, s1, 255, th,
                cv2.LINE_AA, 2), cols[j], 1.0, (cx - R - 4, cy - R - 4, cx + R + 4, cy + R + 4))
            # chú thích
            if side:
                lx, ly = X + 2 * R + kit.px(70), Y + Hd * (j + 0.5) / len(items)
                sw = kit.px(22)
                o[int(ly - sw / 2):int(ly + sw / 2), int(lx):int(lx + sw)] = cols[j]
                kit.num_text(o, it["value"], lx + sw + kit.px(14), ly - kit.px(14), int(kit.px(34)), "lm", D.cl(q / 0.3))
                text_lines(kit, o, it.get("label", ""), lx + sw + kit.px(14), ly + kit.px(20),
                           X + Wd - lx - sw - kit.px(14), int(kit.px(24)), D.cl(q / 0.3), anchor="lm", lines=1)
            else:
                ly = cy + R + kit.px(40) + j * kit.px(44)
                kit.label_text(o, f"{it['value']}  {it.get('label', '')}", cx, ly, int(kit.px(28)), "mm",
                               D.cl(q / 0.3), "Bold", kit.t.get("text"))
        a0 += sweep
    cur = max([j for j, it in enumerate(items) if t >= item_time(it, ta, j, 0.6)], default=-1)
    if cur >= 0:
        kit.num_text(o, items[cur]["value"], cx, cy, int(R * 0.42), "mm", 1.0)
