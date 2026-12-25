"""Khối bảng: cột tiêu đề và các dòng số, dòng đang đọc sáng lên. Dùng cho bảng tổng hợp."""
from __future__ import annotations

import numpy as np

from .. import draw as D
from .common import current, item_time

LABEL = "Bảng"
SAMPLE = {"type": "bang", "title": "TỔNG HỢP TIẾP XÚC CỬ TRI",
          "columns": ["Đợt tiếp xúc cử tri", "Hội nghị", "Lượt cử tri", "Ý kiến"],
          "rows": [{"cells": ["Trước kỳ họp thứ hai", "8", "450", "50"]},
                   {"cells": ["Sau kỳ họp thứ hai", "1", "70", "36"]}]}


def draw(kit, o, x, y, w, h, b, t, ta):
    rows = b.get("rows") or []
    cols = b.get("columns") or []
    if not (rows or cols) or kit.panel(o, x, y, w, h, t, ta, b.get("title", "")) <= 0:
        return
    nc = max([len(cols)] + [len(r.get("cells") or []) for r in rows] + [1])
    top = y + (kit.px(44) if b.get("title") else kit.px(16))
    nrow = len(rows) + (1 if cols else 0)
    s = (y + h - kit.px(16) - top) / max(1, nrow)
    first = 0.44 if nc > 1 else 1.0
    cw = [w * first] + [(w * (1 - first)) / max(1, nc - 1)] * (nc - 1)
    xs = np.cumsum([x] + cw[:-1])
    fam = kit.body_family
    acc = kit.t["accent"]
    if cols:
        q = t - (ta + 0.35)
        if q > 0:
            for c, name in enumerate(cols):
                cs = kit.px(30)
                while D.text_w(name, cs, "Bold", fam) > cw[c] - kit.px(36) and cs > 12:
                    cs -= 1
                anchor = "lm" if c == 0 else "mm"
                xx = xs[c] + kit.px(28) if c == 0 else xs[c] + cw[c] / 2
                D.put_text(o, name, xx + kit.px(60) * (1 - D.eo(q / 0.5)), top + s / 2, cs, acc, "Bold", fam, anchor,
                           D.cl(q / 0.35))
    cur = current(rows, t, ta + 0.5, 0.16)
    for r, row in enumerate(rows):
        t0 = item_time(row, ta + 0.5, r, 0.16)
        q = t - t0
        if q <= 0:
            continue
        yy = top + s * (r + (1 if cols else 0))
        if r == cur and row.get("_t") is not None:
            kit.highlight(o, x + kit.px(16), yy + kit.px(4), w - kit.px(32), s - kit.px(8), D.cl(q / 0.4) * 0.6)
        e = D.eo(q / 0.5)
        for c, cell in enumerate((row.get("cells") or [])[:nc]):
            cell = str(cell)
            if c == 0:
                cs = kit.px(33)
                while D.text_w(cell, cs, "SemiBold", fam) > cw[0] - kit.px(36) and cs > 12:
                    cs -= 1
                kit.label_text(o, cell, xs[0] + kit.px(28) + kit.px(60) * (1 - e), yy + s / 2, cs, "lm",
                               D.cl(q / 0.35), "SemiBold", kit.t.get("text"))
            else:
                cs = int(min(kit.px(56), s * 0.6))
                while D.text_w(cell, cs, "ExtraBold", kit.head_family) > cw[c] - kit.px(20) and cs > 12:
                    cs -= 2
                kit.num_text(o, cell, xs[c] + cw[c] / 2, yy + s / 2, cs, "mm", D.cl(q / 0.35))
        if r < len(rows) - 1 or cols:      # đường kẻ dưới dòng
            ww = int((w / 2 - kit.px(40)) * e)
            if ww > 2:
                line = np.zeros((max(1, kit.px(1.4)), 2 * ww, 3), np.uint8)
                line[:] = D.hexrgb(acc)
                D.put(o, line, np.full(line.shape[:2], 0.55, np.float32), int(x + w / 2 - ww), int(yy + s - 1))
