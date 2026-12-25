"""Biểu đồ đường: đường nối các mốc, vẽ dần tới mốc đang được đọc; số hiện cạnh từng điểm."""
from __future__ import annotations

import cv2
import numpy as np

from .. import draw as D
from .common import blend, colors, count_text, inner, item_time, muted, num_of, shape, text_lines

LABEL = "Biểu đồ đường"
SAMPLE = {"type": "bieu_do_duong", "title": "THU NHẬP BÌNH QUÂN (TRIỆU ĐỒNG)",
          "items": [{"label": "2021", "value": "42"}, {"label": "2022", "value": "48"},
                    {"label": "2023", "value": "55"}, {"label": "2024", "value": "63"}]}


def draw(kit, o, x, y, w, h, b, t, ta):
    items = [it for it in b.get("items") or [] if num_of(it.get("value")) is not None]
    r = inner(kit, o, x, y, w, h, b, t, ta)
    if len(items) < 2 or r is None:
        return
    X, Y, Wd, Hd = r
    vals = [num_of(it["value"]) for it in items]
    lo, hi = min(vals), max(vals)
    if b.get("from_zero", lo >= 0 and lo < hi * 0.35):
        lo = min(0.0, lo)
    span = (hi - lo) or 1
    n = len(items)
    lab_h, top = kit.px(50), Y + kit.px(56)
    base = Y + Hd - lab_h
    pts = [(X + Wd * (j + 0.5) / n, base - (base - top) * (vals[j] - lo) / span) for j in range(n)]
    blend(o, X, base, X + Wd, base + max(1, kit.px(2)), muted(kit), 0.5)
    c = colors(kit, 1)[0]
    ts = [item_time(it, ta, j, 0.6) for j, it in enumerate(items)]
    # tiến độ: đường đi từ điểm j tới j+1 trong 0,8 giây sau khi điểm j+1 được đọc
    path = [pts[0]] if t >= ts[0] else []
    for j in range(1, n):
        if t <= ts[j]:
            break
        u = D.eo((t - ts[j]) / 0.8)
        a, bb = pts[j - 1], pts[j]
        path.append((a[0] + (bb[0] - a[0]) * u, a[1] + (bb[1] - a[1]) * u))
    th = max(2, kit.px(6))
    if len(path) >= 2:
        P = (np.array(path) * 4).astype(np.int32)
        # vùng tô nhạt dưới đường
        poly = np.vstack([P, [[P[-1][0], int(base * 4)], [P[0][0], int(base * 4)]]])
        shape(o, lambda m, x0, y0: cv2.fillPoly(m, [poly - [x0 * 4, y0 * 4]], 255, cv2.LINE_AA, 2), c, 0.18)
        shape(o, lambda m, x0, y0: cv2.polylines(m, [P - [x0 * 4, y0 * 4]], False, 255, th, cv2.LINE_AA, 2), c, 1.0)
    for j, it in enumerate(items):
        q = t - ts[j]
        if q <= 0:
            continue
        px_, py_ = pts[j]
        rr = max(3, kit.px(11))
        shape(o, lambda m, x0, y0: cv2.circle(m, (int((px_ - x0) * 4), int((py_ - y0) * 4)), rr * 4, 255, -1,
                                              cv2.LINE_AA, 2), (255, 255, 255), D.cl(q / 0.3))
        shown = it["value"] if q > 1.1 else count_text(it["value"], D.eo(q / 1.1))
        kit.num_text(o, shown, px_, py_ - kit.px(34), int(kit.px(34)), "mm", D.cl(q / 0.3))
        text_lines(kit, o, it.get("label", ""), px_, base + lab_h / 2, Wd / n * 0.95, int(kit.px(24)), D.cl(q / 0.3))
