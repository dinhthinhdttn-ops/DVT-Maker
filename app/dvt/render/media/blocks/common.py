"""Phần dùng chung của các khối."""
from __future__ import annotations

import re

import numpy as np

from .. import draw as D


def count_text(val: str, u: float) -> str:
    """Số chạy tăng dần, giữ nguyên chữ và cách viết (129.100.000 đồng). Số dưới 20 và dạng 14/14 hiện luôn."""
    if u >= 1 or "/" in val:
        return val

    def f(m):
        z = m.group()
        digits = z.replace(".", "").replace(",", "")
        if not digits.isdigit():
            return z
        n = int(digits)
        if n < 20:
            return z
        q = int(n * u)
        if "." in z or n > 999:
            return f"{q:,}".replace(",", ".")
        return str(q)
    return re.sub(r"\d[\d.]*\d|\d", f, val)


def item_time(it, ta, j, step=0.35):
    v = it.get("_t")
    return float(v) if v is not None else ta + 0.4 + j * step


def appear(t, t0, d=0.5):
    return D.eo((t - t0) / d)


def current(items, t, default_ta, step=0.35):
    cur = -1
    for j, it in enumerate(items):
        if t >= item_time(it, default_ta, j, step):
            cur = j
    return cur


# ------------------------------------------------------------------ dùng cho biểu đồ, sơ đồ
PALETTE = ["accent", "#4a90d9", "#e07b39", "#5cb85c", "#9b59b6", "#e0c341", "#3fb6b0"]


def colors(kit, n):
    pal = kit.t.get("chart") or PALETTE
    return [D.hexrgb(kit.col(pal[i % len(pal)])) for i in range(n)]


def num_of(s) -> float | None:
    """Số đầu tiên trong chuỗi: 129.100.000 đồng → 129100000; 12,5% → 12.5; 1.2 tỷ → 1.2."""
    m = re.search(r"-?\d[\d.,]*", str(s))
    if not m:
        return None
    z = m.group().rstrip(".,")
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?", z):        # 129.100.000 hoặc 1.234,5
        z = z.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d+,\d+", z):                        # 12,5
        z = z.replace(",", ".")
    else:
        z = z.replace(",", "")
    try:
        return float(z)
    except ValueError:
        return None


def inner(kit, o, x, y, w, h, b, t, ta):
    """Vẽ bảng nền; trả vùng bên trong (x, y, w, h) hoặc None khi bảng chưa hiện."""
    if kit.panel(o, x, y, w, h, t, ta, b.get("title", "")) <= 0:
        return None
    top = kit.px(52) if b.get("title") else kit.px(18)
    p = kit.px(22)
    return x + p, y + top, w - 2 * p, h - top - kit.px(18)


def blend(o, x0, y0, x1, y1, color, a=1.0):
    H, W = o.shape[:2]
    x0, y0, x1, y1 = max(0, int(x0)), max(0, int(y0)), min(W, int(round(x1))), min(H, int(round(y1)))
    if x1 <= x0 or y1 <= y0 or a <= 0:
        return
    c = np.array(color, np.float32)
    reg = o[y0:y1, x0:x1].astype(np.float32)
    o[y0:y1, x0:x1] = (reg * (1 - a) + c * a).astype(np.uint8)


def shape(o, fn, color, a=1.0, box=None):
    """Vẽ hình (đường, đa giác, cung) mịn: fn(mask) vẽ lên một mặt nạ 8 bit, rồi pha màu vào o."""
    H, W = o.shape[:2]
    x0, y0, x1, y1 = box or (0, 0, W, H)
    x0, y0, x1, y1 = max(0, int(x0)), max(0, int(y0)), min(W, int(x1)), min(H, int(y1))
    if x1 <= x0 or y1 <= y0 or a <= 0:
        return
    m = np.zeros((y1 - y0, x1 - x0), np.uint8)
    fn(m, x0, y0)
    al = m.astype(np.float32)[..., None] / 255 * a
    reg = o[y0:y1, x0:x1].astype(np.float32)
    o[y0:y1, x0:x1] = (reg * (1 - al) + np.array(color, np.float32) * al).astype(np.uint8)


def fit(kit, s, w, size, weight="SemiBold", lines=2, family=None):
    """Ngắt dòng và thu cỡ chữ cho vừa bề rộng w. Trả (các dòng, cỡ)."""
    fam = family or kit.body_family
    cs = size
    ls = D.wrap(s, w, cs, weight, fam, lines)
    while cs > 12 and max([D.text_w(z, cs, weight, fam) for z in ls] + [0]) > w:
        cs -= 1
        ls = D.wrap(s, w, cs, weight, fam, lines)
    return ls, cs


def text_lines(kit, o, s, cx, cy, w, size, k=1.0, weight="SemiBold", color=None, lines=2, anchor="mm"):
    ls, cs = fit(kit, s, w, size, weight, lines)
    for j, ln in enumerate(ls):
        yy = cy + (j - (len(ls) - 1) / 2) * cs * 1.22
        kit.label_text(o, ln, cx, yy, cs, anchor, k, weight, color)
    return len(ls) * cs * 1.22


def text_color(kit):
    return kit.col(kit.t.get("text", "#ffffff"))


def muted(kit):
    return kit.col(kit.t.get("muted", "#cccccc"))
