"""Trích dẫn: dấu ngoặc lớn, câu trích hiện dần từng dòng, tên người nói ở dưới."""
from __future__ import annotations

from .. import draw as D
from .common import fit, inner, item_time

LABEL = "Trích dẫn"
SAMPLE = {"type": "trich_dan", "items": [{"text": "Dân là gốc, đoàn kết là sức mạnh.", "who": "Ý kiến cử tri"}]}


def draw(kit, o, x, y, w, h, b, t, ta):
    items = b.get("items") or [{"text": b.get("text", ""), "who": b.get("who", "")}]
    it = items[0]
    r = inner(kit, o, x, y, w, h, b, t, ta)
    if not it.get("text") or r is None:
        return
    X, Y, Wd, Hd = r
    q = t - item_time(it, ta, 0)
    if q <= 0:
        return
    kit.num_text(o, "“", X + kit.px(50), Y + kit.px(70), int(kit.px(170)), "mm", D.cl(q / 0.4))
    ls, cs = fit(kit, it["text"], Wd - kit.px(130), int(kit.px(46)), "Bold", 5, kit.t.get("quote_family"))
    tot = len(ls) * cs * 1.3
    y0 = Y + (Hd - tot) / 2 + cs * 0.6
    for j, ln in enumerate(ls):
        e = D.cl((q - 0.15 - j * 0.35) / 0.4)
        kit.label_text(o, ln, X + kit.px(100), y0 + j * cs * 1.3, cs, "lm", e, "Bold", kit.t.get("text"))
    if it.get("who"):
        kit.label_text(o, "— " + it["who"], X + Wd - kit.px(20), y0 + len(ls) * cs * 1.3 + kit.px(20),
                       int(kit.px(28)), "rm", D.cl((q - 0.6) / 0.4), "SemiBold")
