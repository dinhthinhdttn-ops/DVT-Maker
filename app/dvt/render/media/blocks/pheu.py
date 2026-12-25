"""Phễu: các tầng hẹp dần từ trên xuống (vd số hồ sơ nộp, đạt, được duyệt), tầng hiện khi được đọc."""
from __future__ import annotations

import cv2
import numpy as np

from .. import draw as D
from .common import colors, count_text, inner, item_time, shape, text_lines

LABEL = "Phễu"
SAMPLE = {"type": "pheu", "title": "TỪ ĐĂNG KÝ ĐẾN ĐẠT CHUẨN",
          "items": [{"label": "đăng ký", "value": "120 hộ"}, {"label": "đủ điều kiện", "value": "84 hộ"},
                    {"label": "đạt chuẩn", "value": "61 hộ"}]}


def draw(kit, o, x, y, w, h, b, t, ta):
    items = b.get("items") or []
    r = inner(kit, o, x, y, w, h, b, t, ta)
    if not items or r is None:
        return
    X, Y, Wd, Hd = r
    n = len(items)
    cols = colors(kit, n)
    fw = Wd * 0.62
    rh = Hd / n
    for j, it in enumerate(items):
        q = t - item_time(it, ta, j, 0.8)
        if q <= 0:
            continue
        e = D.eo(q / 0.6)
        top_w = fw * (1 - 0.5 * j / n)
        bot_w = fw * (1 - 0.5 * (j + 1) / n)
        cx = X + fw / 2
        y0, y1 = Y + rh * j + kit.px(4), Y + rh * (j + 1) - kit.px(4)
        poly = np.array([[cx - top_w / 2, y0], [cx + top_w / 2, y0], [cx + bot_w / 2, y1], [cx - bot_w / 2, y1]])
        shape(o, lambda m, a, bb, P=poly: cv2.fillPoly(m, [((P - [a, bb]) * 4).astype(np.int32)], 255,
                                                         cv2.LINE_AA, 2), cols[j], 0.9 * e)
        v = it.get("value", "")
        kit.num_text(o, v if q > 1.1 else count_text(v, D.eo(q / 1.1)), cx, (y0 + y1) / 2, int(min(kit.px(44), rh * 0.4)),
                     "mm", D.cl(q / 0.3))
        text_lines(kit, o, it.get("label", ""), X + fw + kit.px(20), (y0 + y1) / 2, Wd - fw - kit.px(20),
                   int(kit.px(28)), D.cl(q / 0.3), "SemiBold", None, 3, "lm")
