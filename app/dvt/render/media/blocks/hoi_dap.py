"""Hỏi và đáp: câu hỏi hiện trước, câu trả lời hiện khi được đọc."""
from __future__ import annotations

from .. import draw as D
from .common import blend, colors, inner, item_time, text_lines

LABEL = "Hỏi đáp"
SAMPLE = {"type": "hoi_dap", "title": "",
          "items": [{"q": "Hộ nào được hỗ trợ?", "a": "Hộ nghèo, cận nghèo có giấy xác nhận của xã."}]}


def draw(kit, o, x, y, w, h, b, t, ta):
    items = b.get("items") or []
    r = inner(kit, o, x, y, w, h, b, t, ta)
    if not items or r is None:
        return
    X, Y, Wd, Hd = r
    c = colors(kit, 1)[0]
    rh = Hd / len(items)
    for j, it in enumerate(items):
        q0 = t - item_time(it, ta, j, 1.2)
        if q0 <= 0:
            continue
        yy = Y + rh * j
        e = D.eo(q0 / 0.5)
        kit.num_text(o, "?", X + kit.px(36), yy + rh * 0.26, int(kit.px(70)), "mm", e)
        text_lines(kit, o, it.get("q", ""), X + kit.px(80), yy + rh * 0.26, Wd - kit.px(90), int(kit.px(36)), e,
                   "ExtraBold", kit.t.get("text"), 2, "lm")
        ta2 = float(it.get("_t2") or (item_time(it, ta, j, 1.2) + 1.6))
        q1 = t - ta2
        if q1 > 0:
            e1 = D.eo(q1 / 0.5)
            blend(o, X + kit.px(70), yy + rh * 0.5, X + kit.px(76), yy + rh * 0.92, c, e1)
            text_lines(kit, o, it.get("a", ""), X + kit.px(96), yy + rh * 0.71, Wd - kit.px(110), int(kit.px(30)), e1,
                       "SemiBold", kit.t.get("text"), 3, "lm")
