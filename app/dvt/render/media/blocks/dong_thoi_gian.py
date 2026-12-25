"""Dòng thời gian: trục ngang, mỗi mốc là một chấm sáng kèm năm và sự việc, hiện khi được đọc."""
from __future__ import annotations

import cv2

from .. import draw as D
from .common import blend, colors, current, inner, item_time, muted, shape, text_lines

LABEL = "Dòng thời gian"
SAMPLE = {"type": "dong_thoi_gian", "title": "CHẶNG ĐƯỜNG",
          "items": [{"label": "1945", "text": "Thành lập"}, {"label": "1986", "text": "Đổi mới"},
                    {"label": "2026", "text": "Về đích nông thôn mới"}]}


def draw(kit, o, x, y, w, h, b, t, ta):
    items = b.get("items") or []
    r = inner(kit, o, x, y, w, h, b, t, ta)
    if not items or r is None:
        return
    X, Y, Wd, Hd = r
    n = len(items)
    vertical = Hd > Wd
    c = colors(kit, 1)[0]
    cur = current(items, t, ta, 0.8)
    if vertical:
        ax = X + kit.px(70)
        blend(o, ax - kit.px(2), Y, ax + kit.px(2), Y + Hd, muted(kit), 0.6)
    else:
        ay = Y + Hd * 0.45
        blend(o, X, ay - kit.px(2), X + Wd, ay + kit.px(2), muted(kit), 0.6)
    for j, it in enumerate(items):
        q = t - item_time(it, ta, j, 0.8)
        if q <= 0:
            continue
        e = D.eo(q / 0.5)
        rr = kit.px(16 if j == cur else 12)
        if vertical:
            px_, py_ = ax, Y + Hd * (j + 0.5) / n
        else:
            px_, py_ = X + Wd * (j + 0.5) / n, ay
        shape(o, lambda m, a, bb: cv2.circle(m, (int((px_ - a) * 4), int((py_ - bb) * 4)), int(rr * 4 * e), 255, -1,
                                             cv2.LINE_AA, 2), c, 1.0)
        if j == cur:
            D.glow(o, px_, py_, rr * 3, rr * 3, 0.4, c)
        if vertical:
            kit.num_text(o, it.get("label", ""), px_ + kit.px(40), py_ - kit.px(20), int(kit.px(40)), "lm", e)
            text_lines(kit, o, it.get("text", ""), px_ + kit.px(40), py_ + kit.px(22), Wd - kit.px(130),
                       int(kit.px(26)), e, "SemiBold", None, 2, "lm")
        else:
            kit.num_text(o, it.get("label", ""), px_, py_ - kit.px(54), int(kit.px(42)), "mm", e)
            text_lines(kit, o, it.get("text", ""), px_, py_ + kit.px(70), Wd / n * 0.94, int(kit.px(26)), e,
                       "SemiBold", None, 3)
