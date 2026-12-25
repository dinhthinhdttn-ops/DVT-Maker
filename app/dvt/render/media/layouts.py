"""Bố cục cảnh. Toạ độ thiết kế theo khung 1920×1080 (ngang) hoặc 1080×1920 (dọc), nhân theo cỡ thật.
Khi bật phụ đề, phần dưới được chừa ra cho phụ đề."""
from __future__ import annotations

import numpy as np

from . import blocks as B
from . import draw as D

LAYOUTS = {
    "anh_lon": "Ảnh lớn, dải tên bên dưới",
    "anh_khoi": "Ảnh lớn và khối số liệu bên cạnh",
    "ba_anh": "3 ảnh ngang, hàng số bên dưới",
    "ba_anh_doc": "3 ảnh dọc và khối số liệu",
    "khoi": "Khối lớn (bảng, số nổi bật, biểu đồ)",
    "tran": "Ảnh tràn màn hình",
    "cuon": "Cuộn giấy mở ra",
    "bia": "Bìa (mở đầu, đầu phần)",
    "ket": "Màn kết",
}
ORDER = list(LAYOUTS)


class Ctx:
    """Mọi thứ một bố cục cần: kit, nguồn ảnh, cảnh, mốc giờ."""

    def __init__(self, r, i, sc, a, b):
        self.r, self.kit, self.src = r, r.kit, r.src
        self.i, self.sc, self.a, self.b = i, sc, a, b
        self.A = a + 0.05
        self.shots = sc.get("shots") or []

    def g(self, x, y, w, h):
        """Đổi toạ độ thiết kế ra điểm ảnh; chừa chỗ dưới cho phụ đề nếu bật."""
        k = self.kit
        top_keep = 0
        sy = self.r.layout_squash
        return (k.px(x), k.px(top_keep + (y - top_keep) * sy), k.px(w), k.px(h * sy))

    def photo(self, w, h, t, slot=None):
        """Ảnh trong khung tại t. slot=None: các cảnh quay nối nhau theo mốc; slot=j: cảnh quay thứ j."""
        sh = self.shots
        mv = float(self.kit.t.get("move", 0.075))
        if not sh:
            return self.r.placeholder(w, h, self.sc.get("title", ""))
        if slot is not None:
            s = sh[slot % len(sh)]
            return self.src.shot_frame(s, t, self.a, self.b, w, h, mv)
        times = [max(self.a, s.get("_t", self.a)) for s in sh]
        times[0] = self.a
        j = max([k for k, x in enumerate(times) if t >= x], default=0)
        kinds = self.kit.t["transitions"].get("photo") or ["mo"]
        for k in (j, j + 1):
            if 1 <= k < len(sh):
                m = kinds[(self.i + k) % len(kinds)]
                d = {"lat": 1.1, "mo": 0.8, "truot": 0.8, "sang": 0.9}.get(m, 0.8)
                e = times[k]
                if abs(t - e) < d / 2:
                    end_prev = times[k]
                    end_cur = times[k + 1] if k + 1 < len(sh) else self.b
                    pa = self.src.shot_frame(sh[k - 1], t, times[k - 1], end_prev, w, h, mv)
                    pb = self.src.shot_frame(sh[k], t, times[k], end_cur, w, h, mv)
                    return D.transition(pa, pb, (t - e) / d + 0.5, m, self.kit.col("accent"))
        end = times[j + 1] if j + 1 < len(sh) else self.b
        return self.src.shot_frame(sh[j], t, times[j], end, w, h, mv)

    def title(self, o, t, over_photo=False):
        sc = self.sc
        if sc.get("title"):
            self.kit.title_chip(o, sc.get("part_label", ""), sc["title"], t, self.A, over_photo)

    def blocks(self):
        return [b for b in (self.sc.get("blocks") or []) if B.get(b.get("type", "")) is not None]


def _first_item_time(b):
    ts = [it.get("_t") for it in (b.get("items") or b.get("rows") or []) if isinstance(it, dict) and it.get("_t")]
    return min(ts) if ts else None


def _block_height(b, default):
    n = len(b.get("items") or b.get("rows") or [])
    if b.get("type") == "so_lieu":
        return {1: 300, 2: 450, 3: 600, 4: 710}.get(n, default)
    return default


# ------------------------------------------------------------------ từng bố cục
def anh_lon(c: Ctx, o, t):
    k = c.kit
    e = D.eo((t - c.A) / 0.8)
    c.title(o, t)
    if k.portrait:
        x, y, w, h = c.g(40, 380, 1000, 750)
        rib_y = k.px(380 + 750 + 140) if not c.r.subtitles else k.px(1300)
    else:
        x, y, w, h = c.g(272, 132, 1376, 774)
        rib_y = y + h + k.px(64 if c.r.subtitles else 22) + k.px(40)
    img = c.photo(w, h, t)
    k.framed(o, img, x, y + k.px(50) * (1 - e), D.cl(e * 1.5))
    k.ribbon(o, c.sc.get("caption", ""), t, c.A + 0.4, rib_y)
    for b in c.blocks()[:1] if k.portrait else []:
        B.draw(k, o, *c.g(60, 1380, 960, 440), b, t, c.A + 0.6)


def anh_khoi(c: Ctx, o, t):
    k = c.kit
    e = D.eo((t - c.A) / 0.8)
    c.title(o, t)
    bl = c.blocks()
    right = c.sc.get("side", "trai") != "phai"       # ảnh bên trái (mặc định), khối bên phải
    if k.portrait:
        x, y, w, h = c.g(40, 300, 1000, 640)
        k.framed(o, c.photo(w, h, t), x, y + k.px(60) * (1 - e), D.cl(e * 1.5))
        if bl:
            B.draw(k, o, *c.g(60, 1060, 960, 760), bl[0], t, c.A + 0.15)
        return
    w, h = k.px(1130), k.px(752)
    fx = k.px(97) if right else k.W - k.px(97) - w
    px = k.px(1291) if right else k.px(72)
    _, y, _, h2 = c.g(0, 150, 0, 752)
    if h2 < h:
        w = int(w * h2 / h)
        h = h2
        if not right:
            fx = k.W - k.px(97) - w
    # khối hiện muộn (số đầu tiên còn lâu mới được đọc): ảnh chiếm cả hai ô trước, khối trượt vào khi sắp tới số
    ta = c.A + 0.15
    first = _first_item_time(bl[0]) if bl else None
    grow = 0.0
    if first is not None and first - 0.7 > c.A + 1.5:
        ta = first - 0.7
        grow = 1 - D.eo((t - ta) / 0.7)
    if grow > 0.001:
        full = (k.px(557) + (px - (fx + w) if right else fx - (px + k.px(557))))
        w2 = int(w + full * grow)
        fx2 = fx if right else fx - (w2 - w)
        img = c.photo(w2, h, t)
        k.framed(o, img, fx2 + (-1 if right else 1) * k.px(140) * (1 - e), y, D.cl(e * 1.5))
    else:
        img = c.photo(w, h, t)
        k.framed(o, img, fx + (-1 if right else 1) * k.px(140) * (1 - e), y, D.cl(e * 1.5))
    if bl and t >= ta:
        b = bl[0]
        ph = _block_height(b, 784) if b.get("type") == "so_lieu" else 784
        _, by, _, bh = c.g(0, 526 - ph / 2 + (14 if b.get("title") else 0), 0, ph)
        B.draw(k, o, px, by, k.px(557), bh, b, t, ta)


def ba_anh(c: Ctx, o, t):
    k = c.kit
    c.title(o, t)
    bl = c.blocks()
    nums = bl[0] if bl else None
    if k.portrait:
        w, h = k.px(310), k.px(413)
        for j in range(3):
            u = D.eo((t - c.A - 0.28 * j) / 0.8)
            xx = k.px(40) + j * (w + k.px(25))
            k.framed(o, c.photo(w, h, t, j), xx, k.px(330) + k.px(200) * (1 - u), D.cl(u * 1.6))
        if nums:
            B.draw(k, o, *c.g(60, 860, 960, 900), nums, t, c.A + 0.4)
        k.ribbon(o, c.sc.get("caption", ""), t, c.A + 0.6, k.px(1830))
        return
    has_n = nums is not None and len(nums.get("items") or []) > 0
    w, h = (k.px(552), k.px(414)) if has_n else (k.px(566), k.px(425))
    _, y, _, _ = c.g(0, 158 if has_n else 236, 0, 0)
    for j in range(3):
        u = D.eo((t - c.A - 0.28 * j) / 0.8)
        xx = (k.W - 3 * w) / 4 + j * (w + (k.W - 3 * w) / 4)
        dx, dy = (-k.px(260), 0, k.px(260))[j] * (1 - u), (0, k.px(220), 0)[j] * (1 - u)
        k.framed(o, c.photo(w, h, t, j), xx + dx, y + dy, D.cl(u * 1.6))
    if c.sc.get("caption"):
        k.ribbon(o, c.sc["caption"], t, c.A + 0.6, c.g(0, 846, 0, 0)[1])
    if has_n:
        items = nums["items"]
        n = len(items)
        ww = min(k.px(1000), (k.px(1728) - k.px(34) * (n - 1)) // n)
        x0 = (k.W - n * ww - k.px(34) * (n - 1)) / 2
        _, ny, _, nh = c.g(0, 652, 0, 196)
        for j, it in enumerate(items):
            t0 = it.get("_t", c.A + 0.5 + 0.4 * j)
            if t > t0 - 0.35:
                one = dict(nums, title="", items=[it])
                B.draw(k, o, int(x0 + j * (ww + k.px(34))), ny, ww, nh, one, t, t0 - 0.35)


def ba_anh_doc(c: Ctx, o, t):
    k = c.kit
    if k.portrait:
        return ba_anh(c, o, t)
    c.title(o, t)
    w, h = k.px(342), k.px(480)
    _, y, _, _ = c.g(0, 260, 0, 0)
    for j in range(3):
        u = D.eo((t - c.A - 0.22 * j) / 0.8)
        k.framed(o, c.photo(w, h, t, j), k.px(98) + j * k.px(394),
                 y + (k.px(260) if j == 1 else 0) * (1 - u) - (k.px(200) * (1 - u) if j == 0 else 0), D.cl(u * 1.6))
    bl = c.blocks()
    if bl:
        B.draw(k, o, *c.g(1291, 186, 557, 628), bl[0], t, c.A + 0.2)


def khoi(c: Ctx, o, t):
    k = c.kit
    bl = c.blocks()
    if not bl:
        return anh_lon(c, o, t)
    b = bl[0]
    grid = b.get("type") == "so_lieu" and len(b.get("items") or []) >= 4
    if not grid:
        c.title(o, t)
    if k.portrait:
        B.draw(k, o, *c.g(50, 250 if not grid else 140, 980, 1500 if not grid else 1640), b, t, c.A)
        return
    if grid:
        B.draw(k, o, *c.g(126, 44, 1668, 950), dict(b, grid=True), t, c.A)
    else:
        B.draw(k, o, *c.g(100, 152, 1720, 790), b, t, c.A)


def tran(c: Ctx, o, t):
    k = c.kit
    img = c.photo(k.W, k.H, t)
    o[:] = img
    g = np.linspace(0.5, 1, k.px(200), dtype=np.float32)[:, None, None]
    o[:len(g)] = (o[:len(g)] * g).astype(np.uint8)
    c.title(o, t, over_photo=True)
    if c.sc.get("caption"):
        g2 = np.linspace(1, 0.45, k.px(260), dtype=np.float32)[:, None, None]
        o[k.H - len(g2):] = (o[k.H - len(g2):] * g2).astype(np.uint8)
        k.ribbon(o, c.sc["caption"], t, c.A + 0.6, k.H - k.px(150 if not c.r.subtitles else 230))


def cuon(c: Ctx, o, t):
    """Cuộn giấy mở ra từ giữa, ảnh trong tờ giấy; 'dong': true thì khép lại cuối cảnh."""
    k = c.kit
    s = t - c.a
    d = c.b - c.a
    mo = D.ss((s + 0.1) / 1.15)
    alpha = 1.0
    if c.sc.get("dong"):
        mo = min(mo, 1 - D.ss((s - (d - 1.05)) / 1.0))
        alpha = D.cl((d - s + 0.05) / 0.3)
    GW, GH = (k.px(1616), k.px(916)) if not k.portrait else (k.px(1000), k.px(1240))
    IW, IH = GW - k.px(80), GH - k.px(52)
    paper = c.r.paper(GW, GH)
    g = paper.copy()
    g[(GH - IH) // 2:(GH - IH) // 2 + IH, (GW - IW) // 2:(GW - IW) // 2 + IW] = c.photo(IW, IH, t)
    z = o.copy() if alpha < 1 else o
    c.r.scroll(z, g, max(0.0, mo))
    if alpha < 1:
        o[:] = (o * (1 - alpha) + z * alpha).astype(np.uint8)


DRAW = {"anh_lon": anh_lon, "anh_khoi": anh_khoi, "ba_anh": ba_anh, "ba_anh_doc": ba_anh_doc, "khoi": khoi,
        "tran": tran, "cuon": cuon}
