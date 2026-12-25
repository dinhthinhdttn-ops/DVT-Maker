"""Sơ đồ quan hệ: ô trung tâm, các ô vệ tinh nối vào, mỗi ô hiện khi được đọc."""
from __future__ import annotations

import math

import cv2
import numpy as np

from .. import draw as D
from .common import blend, colors, inner, item_time, shape, text_lines

LABEL = "Sơ đồ quan hệ"
SAMPLE = {"type": "so_do_quan_he", "center": "Ban Công tác Mặt trận",
          "items": [{"text": "Chi hội Phụ nữ"}, {"text": "Đoàn Thanh niên"}, {"text": "Hội Nông dân"},
                    {"text": "Hội Cựu chiến binh"}]}


def draw(kit, o, x, y, w, h, b, t, ta):
    items = b.get("items") or []
    r = inner(kit, o, x, y, w, h, b, t, ta)
    if not items or r is None:
        return
    X, Y, Wd, Hd = r
    c1, c2 = colors(kit, 2)
    cx, cy = X + Wd / 2, Y + Hd / 2
    n = len(items)
    rx, ry = Wd * 0.36, Hd * 0.36
    bw, bh = min(Wd * 0.3, kit.px(300)), min(Hd * 0.2, kit.px(100))
    th = max(2, kit.px(4))
    for j, it in enumerate(items):
        q = t - item_time(it, ta, j, 0.7)
        if q <= 0:
            continue
        e = D.eo(q / 0.5)
        ang = -math.pi / 2 + 2 * math.pi * j / n
        px_, py_ = cx + rx * math.cos(ang), cy + ry * math.sin(ang)
        mx, my = cx + (px_ - cx) * e, cy + (py_ - cy) * e
        P = np.array([[cx, cy], [mx, my]])
        shape(o, lambda m, a, bb, P=P: cv2.line(m, tuple(((P[0] - [a, bb]) * 4).astype(int)),
                                                 tuple(((P[1] - [a, bb]) * 4).astype(int)), 255, th, cv2.LINE_AA, 2),
              c2, 0.8)
        blend(o, mx - bw / 2, my - bh / 2, mx + bw / 2, my + bh / 2, c2, 0.85 * e)
        text_lines(kit, o, it.get("text") or it.get("label", ""), mx, my, bw - kit.px(16), int(kit.px(26)), e, "Bold",
                   kit.t.get("text"), 2)
    cw, ch = bw * 1.15, bh * 1.2
    blend(o, cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2, c1, 0.95)
    text_lines(kit, o, b.get("center", ""), cx, cy, cw - kit.px(16), int(kit.px(30)), 1.0, "ExtraBold",
               kit.t.get("panel", {}).get("title_fg", "#1b1b1b"), 2)
