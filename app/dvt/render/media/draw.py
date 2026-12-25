"""Nét vẽ dùng chung của bộ dựng thuyết minh: chữ, lớp có độ trong, khung, bảng nền, ánh sáng, bụi sáng,
ảnh trong khung, chuyển cảnh. Ảnh là numpy uint8 RGB; lớp là (rgb uint8, alpha float32 0..1).

Mọi hàm chỉ phụ thuộc tham số đưa vào (không ngẫu nhiên theo lần chạy), để khung hình ở hai tiến trình khác
nhau ra giống nhau.
"""
from __future__ import annotations

import functools
import os

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

cv2.setNumThreads(1)

# ------------------------------------------------------------------ toán
cl = lambda x: min(1.0, max(0.0, float(x)))   # noqa: E731


def eo(x):                     # ease out cubic
    return 1 - (1 - cl(x)) ** 3


def ss(x):                     # smoothstep
    x = cl(x)
    return x * x * (3 - 2 * x)


def back(x):                   # vượt nhẹ rồi về
    x = cl(x) - 1
    return 1 + 2.1 * x ** 3 + 1.1 * x ** 2


def hexrgb(h, default=(255, 255, 255)):
    if isinstance(h, (list, tuple)):
        return tuple(int(v) for v in h[:3])
    try:
        h = str(h).lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except (ValueError, TypeError):
        return default


# ------------------------------------------------------------------ phông chữ
FAMILIES = {
    "montserrat": {"Regular": "Montserrat-Regular.ttf", "SemiBold": "Montserrat-SemiBold.ttf",
                   "Bold": "Montserrat-Bold.ttf", "ExtraBold": "Montserrat-ExtraBold.ttf"},
    "lora": {"Regular": "Lora-Regular.ttf", "SemiBold": "Lora-SemiBold.ttf", "Bold": "Lora-Bold.ttf",
             "ExtraBold": "Lora-Bold.ttf"},
    "hand": {w: "PatrickHand-Regular.ttf" for w in ("Regular", "SemiBold", "Bold", "ExtraBold")},
    "inter": {"Regular": "Inter-Regular.ttf", "SemiBold": "Inter-SemiBold.ttf", "Bold": "Inter-Bold.ttf",
              "ExtraBold": "Inter-Bold.ttf"},
}
FALLBACK = ["Inter-Bold.ttf", "Inter-Bold.otf", "DejaVuSans-Bold.ttf", "arialbd.ttf"]


def _font_dirs():
    out = []
    try:
        from ... import paths
        out.append(paths.asset_path("fonts"))
    except Exception:  # noqa: BLE001
        pass
    out += ["/usr/share/fonts", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts")]
    return out


@functools.lru_cache(None)
def font_path(family: str, weight: str) -> str | None:
    names = [FAMILIES.get(family, FAMILIES["montserrat"]).get(weight)] + \
        [FAMILIES["montserrat"].get(weight), FAMILIES["inter"].get(weight)] + FALLBACK
    for name in names:
        if not name:
            continue
        for d in _font_dirs():
            p = os.path.join(d, name)
            if os.path.exists(p):
                return p
            if os.path.isdir(d) and d.startswith("/usr"):
                for root, _, files in os.walk(d):
                    if name in files:
                        return os.path.join(root, name)
    return None


@functools.lru_cache(256)
def font(size: int, weight: str = "ExtraBold", family: str = "montserrat"):
    p = font_path(family, weight)
    return ImageFont.truetype(p, max(6, int(size))) if p else ImageFont.load_default()


def text_w(s: str, size: int, weight="ExtraBold", family="montserrat") -> float:
    return font(size, weight, family).getlength(s)


def wrap(s: str, width: float, size: int, weight="Bold", family="montserrat", max_lines=3) -> list[str]:
    """Ngắt dòng cân: ưu tiên ngắt sau dấu phẩy, tránh dòng cuối chỉ một chữ."""
    words = s.split()
    if not words:
        return [""]
    if text_w(s, size, weight, family) <= width:
        return [s]
    lines, cur = [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if text_w(t, size, weight, family) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    if len(lines) == 2:               # cân hai dòng
        best = None
        for i in range(1, len(words)):
            a, b = " ".join(words[:i]), " ".join(words[i:])
            m = max(text_w(a, size, weight, family), text_w(b, size, weight, family))
            if m > width:
                continue
            score = m * (0.9 if a.endswith((",", ";", ":")) else 1.0)
            if best is None or score < best[0]:
                best = (score, [a, b])
        if best:
            lines = best[1]
    return lines[:max_lines]


def fit_size(lines_fn, width, size, min_size=12):
    while size > min_size and not lines_fn(size):
        size -= 2
    return size


# ------------------------------------------------------------------ lớp chữ
@functools.lru_cache(512)
def text_layer(s: str, size: int, color=(255, 255, 255), weight="ExtraBold", family="montserrat",
               grad: tuple | None = None, stroke: int = 0, stroke_color=(0, 0, 0), shadow: float = 0.0,
               anchor="lm"):
    """Một dòng chữ thành lớp. grad=(màu trên, màu dưới) cho chữ ánh kim. Trả (rgb, alpha, ox, oy) với
    (ox, oy) là vị trí điểm neo trong lớp."""
    f = font(size, weight, family)
    pad = int(size * 0.5) + stroke * 2 + int(shadow * 2)
    w = int(f.getlength(s)) + 2 * pad + 4
    h = int(size * 1.6) + 2 * pad
    oy = pad + int(size * 0.8)
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).text((pad, oy), s, font=f, fill=255, anchor="lm")
    core = np.asarray(m, np.float32) / 255
    rgb = np.zeros((h, w, 3), np.float32)
    if grad:
        top, bot = np.array(hexrgb(grad[0]), np.float32), np.array(hexrgb(grad[1]), np.float32)
        yy = np.clip((np.arange(h) - (oy - size * 0.45)) / (size * 0.9), 0, 1)[:, None, None]
        rgb[:] = top * (1 - yy) + bot * yy
    else:
        rgb[:] = np.array(hexrgb(color), np.float32)
    al = core.copy()
    if stroke:
        sm = Image.new("L", (w, h), 0)
        ImageDraw.Draw(sm).text((pad, oy), s, font=f, fill=255, anchor="lm", stroke_width=stroke, stroke_fill=255)
        sa = np.asarray(sm, np.float32) / 255
        sc = np.array(hexrgb(stroke_color), np.float32)
        rgb = rgb * core[..., None] + sc * (1 - core[..., None])
        al = np.maximum(al, sa)
    if shadow:
        sh = cv2.GaussianBlur(al, (0, 0), max(1.0, size * 0.06))
        sh = np.roll(sh, (int(size * 0.05) + 1, int(size * 0.04) + 1), (0, 1)) * shadow
        A = al + sh * (1 - al)
        rgb = rgb * (al / np.maximum(A, 1e-4))[..., None]
        al = A
    ox = pad
    if anchor[0] == "m":
        ox = w // 2
    elif anchor[0] == "r":
        ox = w - pad
    return np.clip(rgb, 0, 255).astype(np.uint8), al.astype(np.float32), ox, oy


def put(o, im, al, x, y, k=1.0, sc=1.0):
    """Dán lớp (im, al) lên o tại góc trên trái (x, y), độ đậm k, phóng sc quanh tâm lớp."""
    if k <= 0.003 or im is None:
        return
    H, W = o.shape[:2]
    h, w = al.shape
    if abs(sc - 1) > 1e-3:
        nw, nh = max(1, int(w * sc)), max(1, int(h * sc))
        it = cv2.INTER_AREA if sc < 1 else cv2.INTER_LINEAR
        im = cv2.resize(im, (nw, nh), interpolation=it)
        al = cv2.resize(al, (nw, nh), interpolation=it)
        x, y = x + (w - nw) / 2, y + (h - nh) / 2
        h, w = nh, nw
    x, y = int(round(x)), int(round(y))
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    a = al[y0 - y:y1 - y, x0 - x:x1 - x]
    if k < 1:
        a = a * k
    a = a[..., None]
    d = o[y0:y1, x0:x1]
    d[:] = (d * (1 - a) + im[y0 - y:y1 - y, x0 - x:x1 - x] * a + 0.5).astype(np.uint8)


def put_text(o, s, x, y, size, color=(255, 255, 255), weight="ExtraBold", family="montserrat", anchor="lm",
             k=1.0, grad=None, stroke=0, stroke_color=(0, 0, 0), shadow=0.0, sc=1.0):
    im, al, ox, oy = text_layer(s, int(size), tuple(hexrgb(color)), weight, family,
                                tuple(grad) if grad else None, int(stroke), tuple(hexrgb(stroke_color)),
                                float(shadow), anchor)
    put(o, im, al, x - ox, y - oy, k, sc)
    return im.shape[1] - 2 * ox if anchor[0] == "m" else im.shape[1]


def glow(o, cx, cy, rx, ry, k, c=(255, 220, 130)):
    if k <= 0.003:
        return
    H, W = o.shape[:2]
    x0, x1 = int(max(0, cx - 3 * rx)), int(min(W, cx + 3 * rx))
    y0, y1 = int(max(0, cy - 3 * ry)), int(min(H, cy + 3 * ry))
    if x1 <= x0 or y1 <= y0:
        return
    gx = np.exp(-((np.arange(x0, x1) - cx) / max(rx, 1)) ** 2)
    gy = np.exp(-((np.arange(y0, y1) - cy) / max(ry, 1)) ** 2)
    g = (gy[:, None] * gx[None] * k)[..., None] * np.array(c, np.float32)
    o[y0:y1, x0:x1] = np.clip(o[y0:y1, x0:x1] + g, 0, 255).astype(np.uint8)


@functools.lru_cache(8)
def _motes(W, H, n, seed):
    r = np.random.default_rng(seed)
    return [(r.uniform(0, W), r.uniform(0, H), r.uniform(10, 40), r.uniform(1.0, 3.0), r.uniform(0, 6.3))
            for _ in range(n)]


def dust(o, t, k=1.0, color=(255, 220, 130), n=60, seed=3):
    """Bụi sáng bay chậm lên."""
    if k <= 0:
        return
    H, W = o.shape[:2]
    u = W / 1920 if W > H else W / 1080
    for x, y, v, r, p in _motes(W, H, n, seed):
        yy = (y - v * u * t) % H
        xx = x + 18 * u * np.sin(t * 0.7 + p)
        glow(o, xx, yy, r * 1.6 * u, r * 1.6 * u, k * (0.3 + 0.25 * np.sin(t * 2 + p)), color)


# ------------------------------------------------------------------ hình khối
def rounded_mask(w, h, r):
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), radius=max(0, int(r)), fill=255)
    return np.asarray(m, np.float32) / 255


def linear(h, w, c0, c1, vertical=True):
    c0, c1 = np.array(hexrgb(c0), np.float32), np.array(hexrgb(c1), np.float32)
    n = h if vertical else w
    u = np.linspace(0, 1, n, dtype=np.float32)
    g = c0[None] * (1 - u[:, None]) + c1[None] * u[:, None]
    return np.broadcast_to(g[:, None, :] if vertical else g[None, :, :], (h, w, 3)).copy()


def metal(h, w, stops, angle=True):
    """Dải ánh kim nhiều điểm màu, chéo góc."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u = (xx / max(w, 1) + yy / max(h, 1)) / 2 if angle else yy / max(h, 1)
    out = np.zeros((h, w, 3), np.float32)
    ps = [p for p, _ in stops]
    cs = [np.array(hexrgb(c), np.float32) for _, c in stops]
    for ch in range(3):
        out[..., ch] = np.interp(u, ps, [c[ch] for c in cs])
    return out


def drop_shadow(alpha, blur, k, dx, dy):
    sh = cv2.GaussianBlur(alpha, (0, 0), max(1.0, blur)) * k
    return np.roll(sh, (int(dy), int(dx)), (0, 1))


def with_shadow(rgb, al, pad, blur, k, dx, dy):
    """Thêm lề pad và bóng đổ cho lớp."""
    h, w = al.shape
    A = np.zeros((h + 2 * pad, w + 2 * pad), np.float32)
    R = np.zeros((h + 2 * pad, w + 2 * pad, 3), np.float32)
    A[pad:pad + h, pad:pad + w] = al
    R[pad:pad + h, pad:pad + w] = rgb
    sh = drop_shadow(A, blur, k, dx, dy)
    out_a = A + sh * (1 - A)
    R = R * (A / np.maximum(out_a, 1e-4))[..., None]
    return np.clip(R, 0, 255).astype(np.uint8), out_a.astype(np.float32)


# ------------------------------------------------------------------ ảnh
def load_rgb(path: str, max_side: int = 2600):
    """Đọc ảnh, xoay theo EXIF, thu nhỏ nếu quá lớn."""
    im = Image.open(path)
    im = ImageOps.exif_transpose(im).convert("RGB")
    if max(im.size) > max_side:
        k = max_side / max(im.size)
        im = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)
    return np.asarray(im, np.uint8)


def cover_crop(a, w, h, focus=(0.5, 0.42), zoom=1.0):
    """Cắt ảnh a đầy khung w×h (phóng thêm zoom), giữ điểm focus trong khung."""
    H0, W0 = a.shape[:2]
    s = max(w / W0, h / H0) * zoom
    nw, nh = max(w, int(round(W0 * s))), max(h, int(round(H0 * s)))
    it = cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC
    b = cv2.resize(a, (nw, nh), interpolation=it)
    fx, fy = focus
    x = int(round(min(max(0, fx * nw - w / 2), nw - w)))
    y = int(round(min(max(0, fy * nh - h / 2), nh - h)))
    return b[y:y + h, x:x + w]


def contain_blur(a, w, h, zoom=1.0):
    """Ảnh dọc trong khung ngang (hoặc ngược lại): ảnh nguyên ở giữa, hai bên là nền mờ của chính ảnh đó."""
    H0, W0 = a.shape[:2]
    small = cv2.resize(a, (max(8, w // 8), max(8, h // 8)), interpolation=cv2.INTER_AREA)
    bg = cv2.resize(cover_crop(a, max(8, w // 8), max(8, h // 8)), (w, h), interpolation=cv2.INTER_CUBIC)
    bg = cv2.GaussianBlur(bg, (0, 0), max(4, w / 90))
    bg = (bg.astype(np.float32) * 0.55).astype(np.uint8)
    del small
    s = min(w / W0, h / H0) * zoom
    fw, fh = max(1, int(W0 * s)), max(1, int(H0 * s))
    q = cv2.resize(a, (fw, fh), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    x, y = (w - fw) // 2, (h - fh) // 2
    x0, y0 = max(0, x), max(0, y)
    bg[y0:y0 + min(fh, h), x0:x0 + min(fw, w)] = q[y0 - y:y0 - y + min(fh, h), x0 - x:x0 - x + min(fw, w)]
    return bg


def ken_burns(base, w, h, u, move="vao", amount=0.075):
    """Chuyển động nhẹ trên ảnh base (đã lớn hơn khung một chút), u 0..1 theo thời gian hiện ảnh."""
    H1, W1 = base.shape[:2]
    z = w / W1
    u = 0.5 * u + 0.5 * ss(u)
    fx = fy = 0.5
    if move == "ra":
        s = z * (1 + amount * 1.07 - amount * u)
    elif move in ("phai", "trai"):
        s = z * (1 + amount)
        fx = u if move == "phai" else 1 - u
    elif move == "dung":
        s = z * (1 + amount * 0.3)
    else:
        s = z * (1 + amount * u)
    M = np.float32([[s, 0, -(W1 * s - w) * fx], [0, s, -(H1 * s - h) * fy]])
    return cv2.warpAffine(base, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


# ------------------------------------------------------------------ chuyển cảnh
_grids: dict = {}


def _grid(w, h):
    if (w, h) not in _grids:
        _grids[(w, h)] = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    return _grids[(w, h)]


def transition(a, b, u, kind="mo", accent=(255, 205, 90)):
    """Chuyển từ ảnh a sang b, u 0..1. mo: mờ chồng; sang: vệt sáng quét chéo; truot: trượt ngang;
    lat: lật trang."""
    u = cl(u)
    if u <= 0:
        return a
    if u >= 1:
        return b
    h, w = a.shape[:2]
    if kind == "sang":
        X, Y = _grid(w, h)
        R = w / 1920
        c = -260 * R + (w + 520 * R) * ss(u)
        x = X + 0.35 * (Y - h / 2)
        k = np.clip((c - x) / 3, 0, 1)[..., None]
        o = b * k + a * (1 - k)
        g = np.exp(-((x - c) / (15 * R + 4)) ** 2)[..., None]
        return np.clip(o + g * np.array(accent, np.float32), 0, 255).astype(np.uint8)
    if kind == "truot":
        c = int(w * (1 - ss(u)))
        o = np.empty_like(a)
        k = int(0.35 * (w - c))
        o[:, :c] = a[:, k:k + c]
        o[:, c:] = b[:, :w - c]
        if 0 < c < w - 6:
            o[:, c:c + max(2, w // 480)] = accent
        return o
    if kind == "lat":
        X, Y = _grid(w, h)
        R = w / 1920
        c = (w + 260 * R) - (w + 520 * R) * ss(u)
        f = c + 0.16 * (h / 2 - Y)
        o = np.where((X > f)[..., None], b, a)
        d = X - f
        sh = np.where(d > 0, 1 - 0.5 * np.exp(-d / (70 * R)), 1.0)
        mx = 2 * f - X
        tr = (d <= 0) & (mx < w)
        bk = cv2.remap(a, mx, Y, cv2.INTER_LINEAR)
        ton = 0.62 + 0.42 * np.sin(np.clip(-d / (150 * R), 0, 1) * np.pi / 2) - 0.16 * np.clip(-d / (420 * R), 0, 1)
        paper = np.array([244, 232, 206], np.float32)
        r = np.where(tr[..., None], (bk * 0.22 + paper * 0.78) * ton[..., None], o * sh[..., None])
        return np.clip(r, 0, 255).astype(np.uint8)
    e = ss(u)
    return cv2.addWeighted(a, 1 - e, b, e, 0)
