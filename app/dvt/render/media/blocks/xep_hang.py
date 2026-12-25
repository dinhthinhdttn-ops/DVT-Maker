"""Xếp hạng: thanh ngang xếp từ cao xuống thấp, mỗi thanh chạy ra khi được đọc, có số thứ hạng."""
from __future__ import annotations

from .. import draw as D
from .common import blend, colors, count_text, inner, item_time, num_of, text_lines

LABEL = "Xếp hạng"
SAMPLE = {"type": "xep_hang", "title": "XÃ DẪN ĐẦU PHONG TRÀO",
          "items": [{"label": "Đức Lương", "value": "98 điểm"}, {"label": "Lăng Hiếu", "value": "91 điểm"},
                    {"label": "Quang Long", "value": "87 điểm"}]}


def draw(kit, o, x, y, w, h, b, t, ta):
    items = [it for it in b.get("items") or [] if num_of(it.get("value")) is not None]
    r = inner(kit, o, x, y, w, h, b, t, ta)
    if not items or r is None:
        return
    X, Y, Wd, Hd = r
    order = sorted(range(len(items)), key=lambda j: -num_of(items[j]["value"]))
    if b.get("keep_order"):
        order = list(range(len(items)))
    vmax = max(num_of(it["value"]) for it in items) or 1
    n = len(items)
    row = Hd / n
    lw = Wd * 0.3
    c = colors(kit, 1)[0]
    for rank, j in enumerate(order):
        it = items[j]
        q = t - item_time(it, ta, rank)
        if q <= 0:
            continue
        u = D.eo(q / 1.0)
        cy = Y + row * (rank + 0.5)
        bh = min(row * 0.56, kit.px(58))
        kit.num_text(o, str(rank + 1), X + kit.px(22), cy, int(bh * 0.9), "mm", D.cl(q / 0.3))
        text_lines(kit, o, it.get("label", ""), X + kit.px(50) + lw / 2, cy, lw, int(min(kit.px(30), bh * 0.6)),
                   D.cl(q / 0.3), lines=2)
        bx = X + kit.px(60) + lw
        full = (Wd - lw - kit.px(60) - kit.px(170)) * num_of(it["value"]) / vmax
        blend(o, bx, cy - bh / 2, bx + full * u, cy + bh / 2, c, 0.9 if rank == 0 else 0.7)
        shown = it["value"] if q > 1.1 else count_text(it["value"], u)
        kit.num_text(o, shown, bx + full * u + kit.px(12), cy, int(bh * 0.62), "lm", D.cl(q / 0.3))
