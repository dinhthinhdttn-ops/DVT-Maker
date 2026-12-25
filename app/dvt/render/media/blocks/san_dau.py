"""Sân đấu: mặt sân bóng nhìn từ trên, cầu thủ là chấm theo đội, đường chuyền là mũi tên hiện theo lời đọc."""
from __future__ import annotations

import cv2
import numpy as np

from .. import draw as D
from .common import blend, inner, item_time, shape
from .quy_trinh import _arrow

LABEL = "Sân đấu (bóng đá)"
SAMPLE = {"type": "san_dau", "title": "BÀN THẮNG PHÚT 67",
          "items": [{"label": "10", "x": 0.55, "y": 0.5, "team": 0}, {"label": "7", "x": 0.75, "y": 0.3, "team": 0},
                    {"label": "4", "x": 0.82, "y": 0.45, "team": 1}],
          "moves": [{"from": [0.55, 0.5], "to": [0.75, 0.3]}, {"from": [0.75, 0.3], "to": [0.97, 0.5]}]}


def draw(kit, o, x, y, w, h, b, t, ta):
    r = inner(kit, o, x, y, w, h, b, t, ta)
    if r is None:
        return
    X, Y, Wd, Hd = r
    fw = min(Wd, Hd * 1.55)
    fh = fw / 1.55
    fx, fy = X + (Wd - fw) / 2, Y + (Hd - fh) / 2
    blend(o, fx, fy, fx + fw, fy + fh, (46, 125, 58), 0.95)
    for k in range(0, 10, 2):
        blend(o, fx + fw * k / 10, fy, fx + fw * (k + 1) / 10, fy + fh, (56, 140, 66), 0.9)
    wl = (235, 245, 235)
    th = max(1, kit.px(3))

    def lines(m, a, bb):
        S = lambda px, py: (int((fx + fw * px - a) * 4), int((fy + fh * py - bb) * 4))  # noqa: E731
        cv2.rectangle(m, S(0, 0), S(1, 1), 255, th, cv2.LINE_AA, 2)
        cv2.line(m, S(0.5, 0), S(0.5, 1), 255, th, cv2.LINE_AA, 2)
        cv2.circle(m, S(0.5, 0.5), int(fh * 0.16 * 4), 255, th, cv2.LINE_AA, 2)
        for s in (0, 1):
            x0, x1 = (0, 0.16) if s == 0 else (0.84, 1)
            cv2.rectangle(m, S(x0, 0.2), S(x1, 0.8), 255, th, cv2.LINE_AA, 2)
    shape(o, lines, wl, 0.9)
    teams = [kit.col("accent"), (240, 240, 240)]
    for j, it in enumerate(b.get("items") or []):
        q = t - item_time(it, ta, j, 0.3)
        if q <= 0:
            continue
        px_, py_ = fx + fw * float(it.get("x", 0.5)), fy + fh * float(it.get("y", 0.5))
        rr = kit.px(20)
        shape(o, lambda m, a, bb: cv2.circle(m, (int((px_ - a) * 4), int((py_ - bb) * 4)), rr * 4, 255, -1,
                                             cv2.LINE_AA, 2), teams[int(it.get("team", 0)) % 2], D.cl(q / 0.3))
        if it.get("label"):
            D.put_text(o, str(it["label"]), px_, py_, int(rr * 1.1), (20, 20, 20), "ExtraBold", "montserrat", "mm",
                       D.cl(q / 0.3))
    for j, mv in enumerate(b.get("moves") or []):
        q = t - float(mv.get("_t") or (ta + 1.2 + j * 1.0))
        if q <= 0:
            continue
        u = D.eo(q / 0.7)
        a0 = np.array([fx + fw * mv["from"][0], fy + fh * mv["from"][1]])
        a1 = np.array([fx + fw * mv["to"][0], fy + fh * mv["to"][1]])
        p1 = a0 + (a1 - a0) * u
        if np.hypot(*(p1 - a0)) > kit.px(20):
            _arrow(o, a0[0], a0[1], p1[0], p1[1], (255, 220, 80), max(2, kit.px(5)), 1.0)
