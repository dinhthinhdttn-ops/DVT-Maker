"""Khối danh sách: mục có số thứ tự hiện lần lượt, mục đang đọc sáng lên."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw

from .. import draw as D
from .common import current, item_time

LABEL = "Danh sách"
SAMPLE = {"type": "danh_sach", "title": "CÁC NHIỆM VỤ TRỌNG TÂM",
          "items": [{"text": "Tuyên truyền, vận động Nhân dân"}, {"text": "Chăm lo an sinh xã hội"},
                    {"text": "Xây dựng nông thôn mới"}]}


def _badge(kit, n, d):
    key = ("badge", n, d)

    def make():
        r = d // 2
        m = Image.new("L", (d, d), 0)
        ImageDraw.Draw(m).ellipse((1, 1, d - 2, d - 2), fill=255)
        al = np.asarray(m, np.float32) / 255
        rgb = kit.fill(d, d, "metal").astype(np.uint8)
        fg = kit.t["panel"].get("title_fg", "#1b1b1b")
        D.put_text(rgb, str(n), r, r, int(d * 0.56), fg, "ExtraBold", kit.head_family, "mm")
        return rgb, al
    return kit.c.get_or(key, make)


def draw(kit, o, x, y, w, h, b, t, ta):
    items = b.get("items") or []
    if not items or kit.panel(o, x, y, w, h, t, ta, b.get("title", "")) <= 0:
        return
    n = len(items)
    top = y + (kit.px(44) if b.get("title") else kit.px(20))
    s = (y + h - kit.px(20) - top) / n
    cur = current(items, t, ta)
    d = int(min(kit.px(62), s * 0.72))
    fam = kit.body_family
    for j, it in enumerate(items):
        q = t - item_time(it, ta, j)
        if q <= 0:
            continue
        e = D.eo(q / 0.55)
        yy = top + s * j
        if j == cur and b.get("highlight", True):
            kit.highlight(o, x + kit.px(14), yy + kit.px(5), w - kit.px(28), s - kit.px(10), D.cl(q / 0.4) * 0.6)
        xo = kit.px(70) * (1 - e)
        rgb, al = _badge(kit, j + 1, d)
        D.put(o, rgb, al, x + kit.px(24) + xo, yy + s / 2 - d / 2, D.cl(q / 0.35))
        cs = kit.px(30)
        txt = it.get("text") or it.get("label") or it.get("value") or ""
        tw = w - d - kit.px(70)
        lines = D.wrap(txt, tw, cs, "Bold", fam, 3)
        while (max(D.text_w(z, cs, "Bold", fam) for z in lines) > tw or len(lines) * cs * 1.2 > s) and cs > 13:
            cs -= 1
            lines = D.wrap(txt, tw, cs, "Bold", fam, 3)
        for k, ln in enumerate(lines):
            kit.label_text(o, ln, x + kit.px(24) + d + kit.px(18) + xo,
                           yy + s / 2 + (k - (len(lines) - 1) / 2) * cs * 1.2, cs, "lm", D.cl(q / 0.35), "Bold",
                           kit.t.get("text"))
