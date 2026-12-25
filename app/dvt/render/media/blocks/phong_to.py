"""Phóng to chi tiết: ảnh trong khung, khi được đọc thì phóng dần vào chỗ cần chú ý, có vòng sáng và chú thích."""
from __future__ import annotations

import os

import cv2

from .. import draw as D
from .common import inner, item_time, shape, text_lines

LABEL = "Phóng to chi tiết ảnh"
SAMPLE = {"type": "phong_to", "path": "", "focus": [0.5, 0.4], "zoom": 2.2, "text": "Chi tiết đáng chú ý"}


def _img(kit, path, w, h):
    def make():
        a = D.load_rgb(path)
        return D.cover_crop(a, int(w * 2.4), int(h * 2.4), (0.5, 0.5))
    return kit.c.get_or(("phong_to", path, w, h), make)


def draw(kit, o, x, y, w, h, b, t, ta):
    r = inner(kit, o, x, y, w, h, b, t, ta)
    path = b.get("path", "")
    if r is None or not path or not os.path.exists(path):
        return
    X, Y, Wd, Hd = r
    cap = kit.px(60) if b.get("text") else 0
    iw, ih = int(Wd), int(Hd - cap)
    big = _img(kit, path, iw, ih)
    it = (b.get("items") or [{}])[0]
    q = t - item_time(it, ta, 0)
    z = 1 + (float(b.get("zoom", 2.2)) - 1) * D.ss(q / 1.6) if q > 0 else 1.0
    fx, fy = b.get("focus") or [0.5, 0.5]
    H2, W2 = big.shape[:2]
    cw, ch = W2 / z, H2 / z
    x0 = min(max(0, fx * W2 - cw / 2), W2 - cw)
    y0 = min(max(0, fy * H2 - ch / 2), H2 - ch)
    crop = big[int(y0):int(y0 + ch), int(x0):int(x0 + cw)]
    crop = cv2.resize(crop, (iw, ih), interpolation=cv2.INTER_AREA)
    import numpy as np
    D.put(o, crop, np.ones(crop.shape[:2], np.float32), X, Y)
    if q > 0.8:
        cx, cy = X + (fx * W2 - x0) / cw * iw, Y + (fy * H2 - y0) / ch * ih
        rr = int(min(iw, ih) * 0.2)
        shape(o, lambda m, a, bb: cv2.circle(m, (int((cx - a) * 4), int((cy - bb) * 4)), rr * 4, 255,
                                             max(2, kit.px(5)), cv2.LINE_AA, 2), kit.col("accent"), D.cl((q - 0.8) / 0.4))
    if cap:
        text_lines(kit, o, b.get("text", ""), X + Wd / 2, Y + ih + cap / 2, Wd, int(kit.px(30)), D.cl(q / 0.4), "Bold",
                   kit.t.get("text"), 1)
