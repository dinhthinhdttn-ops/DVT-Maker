"""Phần dùng chung của các khối."""
from __future__ import annotations

import re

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
