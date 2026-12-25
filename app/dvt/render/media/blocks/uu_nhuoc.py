"""Ưu điểm và hạn chế: hai cột, dấu cộng và dấu trừ, mục hiện khi được đọc."""
from __future__ import annotations

from .. import draw as D
from .common import blend, inner, item_time, text_lines

LABEL = "Ưu điểm, hạn chế"
SAMPLE = {"type": "uu_nhuoc", "title": "ĐIỆN MẶT TRỜI MÁI NHÀ",
          "items": [{"text": "Giảm tiền điện", "kind": "uu"}, {"text": "Bền 20 năm", "kind": "uu"},
                    {"text": "Vốn ban đầu lớn", "kind": "nhuoc"}]}


def draw(kit, o, x, y, w, h, b, t, ta):
    items = b.get("items") or []
    r = inner(kit, o, x, y, w, h, b, t, ta)
    if not items or r is None:
        return
    X, Y, Wd, Hd = r
    heads = b.get("heads") or ["Ưu điểm", "Hạn chế"]
    cols = [(64, 170, 90), (210, 70, 60)]
    half = Wd / 2
    for side in (0, 1):
        cx = X + half * side + half / 2
        kit.label_text(o, heads[side], cx, Y + kit.px(26), int(kit.px(34)), "mm", 1.0, "ExtraBold",
                       "#%02x%02x%02x" % cols[side])
        blend(o, X + half * side + kit.px(10), Y + kit.px(52), X + half * (side + 1) - kit.px(10), Y + kit.px(56),
              cols[side], 0.9)
        mine = [it for it in items if (it.get("kind", "uu") == "nhuoc") == bool(side)]
        rh = (Hd - kit.px(70)) / max(1, len(mine))
        for j, it in enumerate(mine):
            q = t - item_time(it, ta, items.index(it), 0.6)
            if q <= 0:
                continue
            e = D.eo(q / 0.5)
            yy = Y + kit.px(70) + rh * (j + 0.5)
            kit.num_text(o, "+" if side == 0 else "−", X + half * side + kit.px(34), yy, int(kit.px(44)), "mm", e)
            text_lines(kit, o, it.get("text", ""), X + half * side + kit.px(64), yy, half - kit.px(84),
                       int(kit.px(28)), e, "SemiBold", kit.t.get("text"), 3, "lm")
