"""Khối con số: 1 đến 6 số lớn, mỗi số hiện đúng lúc giọng đọc tới, số chạy khoảng 1,1 giây."""
from __future__ import annotations

import numpy as np

from .. import draw as D
from .common import appear, count_text, item_time

LABEL = "Con số"
SAMPLE = {"type": "so_lieu", "title": "KẾT QUẢ NỔI BẬT",
          "items": [{"value": "129.100.000 đồng", "label": "tiền ủng hộ"},
                    {"value": "50 xe đạp", "label": "dành tặng học sinh khó khăn"},
                    {"value": "14/14 xóm", "label": "tổ chức Ngày hội"}]}


def _cell(kit, o, x, y, w, h, val, lab, q, big):
    """Một ô số: số lớn ở trên, nhãn ở dưới, căn giữa ô."""
    e = D.eo(q / 0.5)
    fam = kit.body_family
    cs = big
    while D.text_w(val, cs, "ExtraBold", kit.head_family) > w - kit.px(24) and cs > 14:
        cs -= 2
    lb = max(14, int(cs * 0.44))
    lines = D.wrap(lab, w - kit.px(20), lb, "SemiBold", fam, 3)
    while max([D.text_w(z, lb, "SemiBold", fam) for z in lines] + [0]) > w - kit.px(14) and lb > 12:
        lb -= 1
    tot = cs * 0.86 + kit.px(14) + len(lines) * (lb * 1.25)
    if tot > h:
        k = h / tot
        cs, lb = int(cs * k), max(12, int(lb * k))
        tot = cs * 0.86 + kit.px(14) + len(lines) * (lb * 1.25)
    yy = y + (h - tot) / 2 + cs * 0.43 + kit.px(26) * (1 - e)
    shown = val if q > 1.15 else count_text(val, D.eo(q / 1.15))
    g = np.exp(-((q - 0.35) / 0.28) ** 2)
    if kit.dark:
        D.glow(o, x + w / 2, yy, w * 0.32, kit.px(34), 0.42 * g, D.hexrgb(kit.t["accent"]))
    kit.num_text(o, shown, x + w / 2, yy, cs, "mm", D.cl(q / 0.3))
    for j, ln in enumerate(lines):
        kit.label_text(o, ln, x + w / 2, yy + cs * 0.43 + kit.px(14) + lb * 1.25 * (j + 0.5), lb, "mm",
                       D.cl(q / 0.3))


def draw(kit, o, x, y, w, h, b, t, ta):
    items = b.get("items") or []
    if not items:
        return
    n = len(items)
    title = b.get("title", "")
    grid = b.get("grid") or (n >= 4 and w > h * 1.4)
    if grid:          # bảng số nổi bật: mỗi số một ô
        cols = 3 if n > 4 else 2
        if kit.portrait:
            cols = 2
        rows = int(np.ceil(n / cols))
        top = y + (kit.px(110) if title else 0)
        if title:
            u = D.eo((t - ta) / 0.7)
            D.put_text(o, title, x + w / 2, y + kit.px(44) - kit.px(20) * (1 - u), kit.px(58 if not kit.portrait else 50),
                       kit.t["accent"], "ExtraBold", kit.head_family, "mm", D.cl(u * 1.5),
                       grad=kit.number_style().get("grad"), shadow=0.6 if kit.dark else 0)
        gap = kit.px(40)
        cw = (w - gap * (cols - 1)) / cols
        ch = (y + h - top - gap * (rows - 1)) / rows
        for j, it in enumerate(items):
            t0 = item_time(it, ta, j, 0.55)
            q = t - t0
            if q <= -0.35:
                continue
            cx = x + (j % cols) * (cw + gap)
            cy = top + (j // cols) * (ch + gap)
            if kit.panel(o, int(cx), int(cy), int(cw), int(ch), t, t0 - 0.35) > 0 and q > 0:
                _cell(kit, o, cx, cy, cw, ch, it.get("value", ""), it.get("label", ""), q,
                      kit.px(64 if not kit.portrait else 60))
        return
    if kit.panel(o, x, y, w, h, t, ta, title) <= 0:
        return
    top = y + (kit.px(38) if title else kit.px(16))
    s = (y + h - kit.px(14) - top) / n
    big = kit.px({1: 76, 2: 66, 3: 62, 4: 56}.get(n, 48))
    for j, it in enumerate(items):
        q = t - item_time(it, ta, j)
        if q <= 0:
            continue
        yy = top + s * j
        _cell(kit, o, x + kit.px(22), yy, w - kit.px(44), s, it.get("value", ""), it.get("label", ""), q, big)
        if j:               # vạch ngăn mờ hai đầu
            ww = int((w - kit.px(120)) / 2 * D.eo(q / 0.6))
            if ww > 2:
                xs = np.arange(-ww, ww)
                k = (np.clip(1 - np.abs(xs) / ((w - kit.px(120)) / 2), 0, 1) ** 0.7 * 0.8)[None]
                line = np.zeros((max(2, kit.px(2)), 2 * ww, 3), np.uint8)
                line[:] = D.hexrgb(kit.t["accent"])
                D.put(o, line, np.repeat(k, line.shape[0], 0).astype(np.float32), int(x + w / 2 - ww), int(yy))
