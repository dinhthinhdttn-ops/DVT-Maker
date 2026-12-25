"""So sánh hai bên: hai cột đối diện, mỗi bên tên, số và ghi chú; chữ VS hoặc mũi tên ở giữa."""
from __future__ import annotations

from .. import draw as D
from .common import blend, colors, count_text, inner, item_time, text_lines

LABEL = "So sánh"
SAMPLE = {"type": "so_sanh", "title": "TRƯỚC VÀ SAU",
          "items": [{"title": "Năm 2020", "value": "38 hộ nghèo", "label": "tỉ lệ 4,2%"},
                    {"title": "Năm 2025", "value": "12 hộ nghèo", "label": "tỉ lệ 1,3%"}]}


def draw(kit, o, x, y, w, h, b, t, ta):
    items = (b.get("items") or [])[:2]
    r = inner(kit, o, x, y, w, h, b, t, ta)
    if len(items) < 2 or r is None:
        return
    X, Y, Wd, Hd = r
    cols = colors(kit, 2)
    mid = b.get("mid", "→" if b.get("arrow", True) else "VS")
    half = Wd * 0.42
    for j, it in enumerate(items):
        q = t - item_time(it, ta, j, 0.8)
        if q <= 0:
            continue
        e = D.eo(q / 0.6)
        cx = X + (half / 2 if j == 0 else Wd - half / 2) + (-1 if j == 0 else 1) * kit.px(60) * (1 - e)
        blend(o, cx - half / 2, Y + kit.px(8), cx + half / 2, Y + kit.px(16), cols[j], e)
        text_lines(kit, o, it.get("title", ""), cx, Y + kit.px(56), half, int(kit.px(34)), D.cl(q / 0.3), "Bold")
        v = it.get("value", "")
        shown = v if q > 1.1 else count_text(v, D.eo(q / 1.1))
        cs = int(kit.px(64))
        while D.text_w(shown, cs, "ExtraBold", kit.head_family) > half and cs > 16:
            cs -= 2
        kit.num_text(o, shown, cx, Y + Hd * 0.52, cs, "mm", D.cl(q / 0.3))
        text_lines(kit, o, it.get("label", ""), cx, Y + Hd * 0.52 + cs * 0.6 + kit.px(36), half, int(kit.px(26)),
                   D.cl(q / 0.3), lines=3)
    q1 = t - item_time(items[1], ta, 1, 0.8)
    if q1 > 0:
        kit.num_text(o, mid, X + Wd / 2, Y + Hd * 0.52, int(kit.px(70)), "mm", D.cl(q1 / 0.4))
