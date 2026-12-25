"""Biểu đồ cột: mỗi cột mọc lên đúng lúc giọng đọc tới số của nó, số trên đầu cột chạy tăng."""
from __future__ import annotations

from .. import draw as D
from .common import blend, colors, count_text, inner, item_time, muted, num_of, text_lines

LABEL = "Biểu đồ cột"
SAMPLE = {"type": "bieu_do_cot", "title": "SỐ HỘ NGHÈO QUA CÁC NĂM",
          "items": [{"label": "2022", "value": "86 hộ"}, {"label": "2023", "value": "64 hộ"},
                    {"label": "2024", "value": "41 hộ"}, {"label": "2025", "value": "23 hộ"}]}


def draw(kit, o, x, y, w, h, b, t, ta, horizontal=False):
    items = [it for it in b.get("items") or [] if num_of(it.get("value")) is not None]
    r = inner(kit, o, x, y, w, h, b, t, ta)
    if not items or r is None:
        return
    X, Y, Wd, Hd = r
    vals = [num_of(it["value"]) for it in items]
    vmax = max(max(vals), 1e-9)
    n = len(items)
    cols = colors(kit, 1 if not b.get("multi") else n)
    lab_h = kit.px(54)
    num_h = kit.px(50)
    base = Y + Hd - lab_h
    top = Y + num_h
    slot = Wd / n
    bw = min(slot * 0.62, kit.px(150))
    blend(o, X, base, X + Wd, base + max(1, kit.px(3)), muted(kit), 0.6)
    for j, it in enumerate(items):
        q = t - item_time(it, ta, j)
        if q <= 0:
            continue
        u = D.eo(q / 1.1)
        cx = X + slot * (j + 0.5)
        hh = (base - top) * vals[j] / vmax * u
        c = cols[j % len(cols)]
        blend(o, cx - bw / 2, base - hh, cx + bw / 2, base, c, 0.92)
        blend(o, cx - bw / 2, base - hh, cx + bw / 2, base - hh + max(2, kit.px(4)), (255, 255, 255), 0.35 * u)
        shown = it["value"] if q > 1.15 else count_text(it["value"], u)
        cs = int(min(kit.px(40), slot * 0.24))
        kit.num_text(o, shown, cx, base - hh - kit.px(24), cs, "mm", D.cl(q / 0.3))
        text_lines(kit, o, it.get("label", ""), cx, base + lab_h / 2, slot * 0.95, int(kit.px(26)), D.cl(q / 0.3))
