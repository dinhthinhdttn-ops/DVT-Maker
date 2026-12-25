"""Quy trình: các bước nối bằng mũi tên, bước nào được đọc thì hiện và sáng lên."""
from __future__ import annotations

import cv2
import numpy as np

from .. import draw as D
from .common import blend, colors, current, inner, item_time, shape, text_lines

LABEL = "Quy trình các bước"
SAMPLE = {"type": "quy_trinh", "title": "CÁC BƯỚC ĐĂNG KÝ",
          "items": [{"text": "Nộp hồ sơ"}, {"text": "Thẩm định"}, {"text": "Niêm yết công khai"}, {"text": "Cấp giấy"}]}


def _arrow(o, x0, y0, x1, y1, col, th, k):
    P = np.array([[x0, y0], [x1, y1]], np.float32)
    d = P[1] - P[0]
    L = float(np.hypot(*d)) or 1
    u = d / L
    nrm = np.array([-u[1], u[0]])
    hs = th * 3.2
    tip = P[1]
    head = np.array([tip, tip - u * hs + nrm * hs * 0.6, tip - u * hs - nrm * hs * 0.6])
    body = np.array([P[0], tip - u * hs * 0.8])
    shape(o, lambda m, a, b: (cv2.line(m, tuple(((body[0] - [a, b]) * 4).astype(int)),
                                       tuple(((body[1] - [a, b]) * 4).astype(int)), 255, int(th), cv2.LINE_AA, 2),
                              cv2.fillPoly(m, [((head - [a, b]) * 4).astype(np.int32)], 255, cv2.LINE_AA, 2)), col, k)


def draw(kit, o, x, y, w, h, b, t, ta):
    items = b.get("items") or []
    r = inner(kit, o, x, y, w, h, b, t, ta)
    if not items or r is None:
        return
    X, Y, Wd, Hd = r
    n = len(items)
    vertical = Hd > Wd * 0.9 or b.get("vertical")
    c = colors(kit, 1)[0]
    cur = current(items, t, ta, 0.8)
    th = max(2, kit.px(5))
    for j, it in enumerate(items):
        q = t - item_time(it, ta, j, 0.8)
        if q <= 0:
            continue
        e = D.eo(q / 0.5)
        if vertical:
            bh = Hd / n
            bx, by, bw, bb = X + Wd * 0.08, Y + bh * j + bh * 0.12, Wd * 0.84, bh * 0.62
        else:
            bw = Wd / n
            bx, by, bw, bb = X + bw * j + bw * 0.1, Y + Hd * 0.28, bw * 0.8, Hd * 0.44
        blend(o, bx, by, bx + bw, by + bb, c, (0.85 if j == cur else 0.45) * e)
        kit.num_text(o, str(j + 1), bx + (kit.px(30) if vertical else bw / 2),
                     by + (bb / 2 if vertical else -kit.px(30)), int(kit.px(40)), "mm", D.cl(q / 0.3))
        tx = bx + (kit.px(60) + (bw - kit.px(60)) / 2 if vertical else bw / 2)
        tw = bw - (kit.px(80) if vertical else kit.px(16))
        text_lines(kit, o, it.get("text") or it.get("label", ""), tx, by + bb / 2, tw, int(kit.px(28)), e, "Bold",
                   kit.t.get("text"), lines=3)
        if j > 0:
            if vertical:
                _arrow(o, X + Wd / 2, by - bh * 0.34, X + Wd / 2, by - kit.px(4), c, th, D.cl(q / 0.4))
            else:
                _arrow(o, bx - (Wd / n) * 0.2 + kit.px(2), by + bb / 2, bx - kit.px(4), by + bb / 2, c, th, D.cl(q / 0.4))
