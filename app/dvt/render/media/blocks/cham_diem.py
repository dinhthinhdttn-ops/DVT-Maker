"""Chấm điểm: mỗi tiêu chí một thanh đo đầy dần tới số điểm trên thang (mặc định thang 10)."""
from __future__ import annotations

from .. import draw as D
from .common import blend, colors, inner, item_time, muted, num_of, text_lines

LABEL = "Chấm điểm"
SAMPLE = {"type": "cham_diem", "title": "ĐÁNH GIÁ SẢN PHẨM", "max": 10,
          "items": [{"label": "Hương vị", "value": "9"}, {"label": "Giá", "value": "7,5"},
                    {"label": "Đóng gói", "value": "8"}]}


def draw(kit, o, x, y, w, h, b, t, ta):
    items = [it for it in b.get("items") or [] if num_of(it.get("value")) is not None]
    r = inner(kit, o, x, y, w, h, b, t, ta)
    if not items or r is None:
        return
    X, Y, Wd, Hd = r
    mx = float(b.get("max") or 10)
    c = colors(kit, 1)[0]
    rh = Hd / len(items)
    lw = Wd * 0.34
    for j, it in enumerate(items):
        q = t - item_time(it, ta, j, 0.6)
        if q <= 0:
            continue
        u = D.eo(q / 1.0)
        cy = Y + rh * (j + 0.5)
        bh = min(rh * 0.36, kit.px(30))
        text_lines(kit, o, it.get("label", ""), X + lw / 2, cy, lw, int(kit.px(28)), D.cl(q / 0.3), "Bold", None, 2)
        bx, bw = X + lw + kit.px(10), Wd - lw - kit.px(140)
        blend(o, bx, cy - bh / 2, bx + bw, cy + bh / 2, muted(kit), 0.25)
        v = min(mx, num_of(it["value"]))
        blend(o, bx, cy - bh / 2, bx + bw * v / mx * u, cy + bh / 2, c, 0.95)
        s = f"{v * u:.1f}".rstrip("0").rstrip(".").replace(".", ",") if q < 1.0 else it["value"]
        kit.num_text(o, f"{s}/{mx:g}", bx + bw + kit.px(16), cy, int(kit.px(36)), "lm", D.cl(q / 0.3))
