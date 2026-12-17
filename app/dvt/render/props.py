"""Vẽ bề mặt các đạo cụ trên bàn. Mỗi hàm trả về (ảnh RGBA, rộng_cm, cao_cm).

Hình vẽ bằng code (PIL + numpy): không dùng ảnh báo, không logo thật, không mặt người thật.
Lấy từ skill DVT Crime Doc, thêm đạo cụ cho video phân tích và các kiểu dựng mới.
"""
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

PX = 40  # diem anh tren 1 cm

def _asset_fonts():
    try:
        from .. import paths
        return [paths.asset_path("fonts")]
    except Exception:  # noqa: BLE001
        return []


FONT_DIRS = _asset_fonts() + ["/usr/share/fonts"]
FONT_FILES = {
    "mono": ["cour.ttf", "FreeMono.ttf", "DejaVuSansMono.ttf"],
    "monob": ["courbd.ttf", "FreeMonoBold.ttf", "DejaVuSansMono-Bold.ttf"],
    "serifb": ["timesbd.ttf", "DejaVuSerif-Bold.ttf", "LiberationSerif-Bold.ttf"],
    "serif": ["times.ttf", "DejaVuSerif.ttf", "LiberationSerif-Regular.ttf"],
    "hand": ["PatrickHand-Regular.ttf", "LiberationSerif-Italic.ttf", "timesi.ttf", "DejaVuSerif-Italic.ttf"],
    "sansb": ["Inter-Bold.ttf", "Inter-Bold.otf", "arialbd.ttf", "DejaVuSans-Bold.ttf"],
    "sans": ["Inter-SemiBold.ttf", "Inter-SemiBold.otf", "Inter-Regular.ttf", "arial.ttf", "DejaVuSans.ttf"],
}
_font_paths = {}
_font_cache = {}


def _find_font(kind):
    if kind in _font_paths:
        return _font_paths[kind]
    names = FONT_FILES[kind]
    found = None
    win = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts")
    for name in names:
        for d in FONT_DIRS + [win]:
            for root, _, files in os.walk(d):
                if name in files:
                    found = os.path.join(root, name)
                    break
            if found:
                break
        if found:
            break
    _font_paths[kind] = found
    return found


def font(kind, size_px):
    key = (kind, int(size_px))
    if key not in _font_cache:
        p = _find_font(kind)
        _font_cache[key] = ImageFont.truetype(p, int(size_px)) if p else ImageFont.load_default()
    return _font_cache[key]


def rng_for(seed):
    # hash() của Python đổi theo từng lần chạy; dùng crc32 để tiến trình con vẽ ra y hệt
    import zlib
    return np.random.default_rng(zlib.crc32(str(seed).encode("utf-8")))


# ---------- vat lieu ----------

def noise(h, w, scale, rng):
    """Nhieu muot (value noise) kich thuoc h x w, hat co 'scale' px."""
    gh, gw = max(2, h // scale + 2), max(2, w // scale + 2)
    g = rng.random((gh, gw)).astype(np.float32)
    return np.array(Image.fromarray((g * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC), np.float32) / 255.0


def paper(w_cm, h_cm, color, rng, age=0.5, grain=0.05):
    w, h = int(w_cm * PX), int(h_cm * PX)
    base = np.array(color, np.float32)[None, None, :]
    n1 = noise(h, w, max(8, w // 6), rng)
    n2 = noise(h, w, 6, rng)
    shade = 1 - age * 0.18 * n1 - grain * n2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    edge = np.minimum(np.minimum(xx, w - 1 - xx), np.minimum(yy, h - 1 - yy))
    shade *= 1 - 0.18 * age * np.exp(-edge / (0.6 * PX))
    rgb = np.clip(base * shade[..., None], 0, 255)
    # vet o, vet ca phe nhat
    if age > 0.3:
        for _ in range(int(rng.integers(1, 4))):
            cx, cy, r = rng.random() * w, rng.random() * h, (0.5 + rng.random() * 2.5) * PX
            d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
            rgb *= (1 - 0.07 * age * np.exp(-(d / r) ** 2))[..., None]
    img = np.dstack([rgb, np.full((h, w), 255, np.float32)]).astype(np.uint8)
    return Image.fromarray(img, "RGBA")


def wrap(draw, text, fnt, maxw):
    out = []
    for para in text.split("\n"):
        words, line = para.split(" "), ""
        for wd in words:
            t = (line + " " + wd).strip()
            if draw.textlength(t, font=fnt) <= maxw or not line:
                line = t
            else:
                out.append(line)
                line = wd
        out.append(line)
    return out


def fit_font(draw, text, kind, maxw, start_px, min_px=10):
    s = start_px
    while s > min_px:
        f = font(kind, s)
        if max(draw.textlength(t, font=f) for t in text.split("\n")) <= maxw:
            return f
        s -= 2
    return font(kind, min_px)


def ink(img, layer, opacity=0.92, rng=None, rough=0.35):
    """Ap lop muc (RGBA) len giay: muc loang, co cho mat muc."""
    la = np.array(layer, np.float32)
    a = la[..., 3] / 255.0
    if rng is not None and rough > 0:
        h, w = a.shape
        n = noise(h, w, 3, rng) * 0.6 + noise(h, w, 14, rng) * 0.4
        a = a * np.clip((n + 0.6 - rough * 0.9) * 2.0, 0.3, 1.0)
    a *= opacity
    base = np.array(img, np.float32)
    rgb = base[..., :3] * (1 - a[..., None]) + la[..., :3] * a[..., None]
    base[..., :3] = rgb
    return Image.fromarray(base.astype(np.uint8), "RGBA")


def stamp_layer(size, text, rng, color=(178, 24, 30), shape="rect", angle=None, sub=None):
    w, h = size
    lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    col = color + (255,)
    sw = max(3, int(0.09 * PX))
    if shape == "rect":
        bw = int(w * 0.92)
        f = fit_font(d, text, "sansb", bw - 6 * sw, int(h * 0.5))
        tw = d.textlength(text, font=f)
        bh = int(f.size * 1.55) + (int(f.size * 0.5) if sub else 0)
        x0, y0 = (w - bw) // 2, (h - bh) // 2
        d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=sw * 2, outline=col, width=sw)
        d.rounded_rectangle([x0 + sw * 2, y0 + sw * 2, x0 + bw - sw * 2, y0 + bh - sw * 2], radius=sw, outline=col, width=max(1, sw // 2))
        d.text(((w - tw) / 2, y0 + bh * 0.5 - (f.size * 0.25 if sub else 0)), text, font=f, fill=col, anchor="lm")
        if sub:
            fs = font("sans", int(f.size * 0.36))
            d.text((w / 2, y0 + bh - sw * 3.2), sub, font=fs, fill=col, anchor="ms")
    else:  # tron
        r = min(w, h) // 2 - sw
        cx, cy = w // 2, h // 2
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col, width=sw)
        d.ellipse([cx - r * 0.72, cy - r * 0.72, cx + r * 0.72, cy + r * 0.72], outline=col, width=max(1, sw // 2))
        f = fit_font(d, text, "sansb", r * 1.25, int(r * 0.42))
        d.text((cx, cy), text, font=f, fill=col, anchor="mm")
        if sub:
            fs = font("sans", int(r * 0.2))
            d.text((cx, cy + r * 0.48), sub, font=fs, fill=col, anchor="mm")
        # chu chay vong tron (ki hieu, khong phai con dau that)
        for k in range(18):
            a0 = k / 18 * 2 * math.pi
            x = cx + math.cos(a0) * r * 0.86
            y = cy + math.sin(a0) * r * 0.86
            d.ellipse([x - sw * 0.45, y - sw * 0.45, x + sw * 0.45, y + sw * 0.45], fill=col)
    ang = angle if angle is not None else float(rng.uniform(-14, 14))
    return lay.rotate(ang, resample=Image.BICUBIC, expand=False)


# ---------- hinh minh hoa tu ve (anh polaroid) ----------

def art(kind, s, rng):
    """Hinh minh hoa don sac kich thuoc s x s (khong co mat nguoi)."""
    im = Image.new("RGB", (s, s), (40, 48, 60))
    d = ImageDraw.Draw(im)
    # nen: anh sang xien
    g = np.linspace(0, 1, s)[None, :] * 0.5 + np.linspace(0, 1, s)[:, None] * 0.5
    bg = (np.array([70, 82, 96])[None, None] * (0.55 + 0.6 * g[..., None])).clip(0, 255).astype(np.uint8)
    im = Image.fromarray(bg)
    d = ImageDraw.Draw(im)
    dark = (18, 20, 26)
    lite = (150, 160, 170)
    if kind == "silhouette":
        cx = s / 2
        d.ellipse([cx - s * .16, s * .2, cx + s * .16, s * .52], fill=dark)
        d.rounded_rectangle([cx - s * .34, s * .55, cx + s * .34, s * 1.1], radius=int(s * .18), fill=dark)
        f = font("sansb", int(s * .3))
        d.text((cx, s * .38), "?", font=f, fill=(200, 70, 60), anchor="mm")
    elif kind == "bank":
        y0 = s * .3
        d.polygon([(s * .12, y0), (s * .5, s * .12), (s * .88, y0)], fill=lite)
        d.rectangle([s * .14, y0, s * .86, y0 + s * .06], fill=lite)
        for k in range(5):
            x = s * (.2 + k * .145)
            d.rectangle([x, y0 + s * .08, x + s * .07, s * .78], fill=lite)
        d.rectangle([s * .1, s * .78, s * .9, s * .86], fill=lite)
        d.rectangle([0, s * .86, s, s], fill=dark)
    elif kind == "house":
        for k, (x, hh) in enumerate([(.08, .45), (.36, .6), (.62, .38)]):
            x0, x1, yb = s * x, s * (x + .28), s * .85
            yt = yb - s * hh
            d.rectangle([x0, yt, x1, yb], fill=lite)
            d.polygon([(x0 - s * .02, yt), ((x0 + x1) / 2, yt - s * .12), (x1 + s * .02, yt)], fill=lite)
            for j in range(int(hh * 6)):
                d.rectangle([x0 + s * .06, yt + s * (.06 + j * .09), x0 + s * .11, yt + s * (.1 + j * .09)], fill=dark)
                d.rectangle([x1 - s * .11, yt + s * (.06 + j * .09), x1 - s * .06, yt + s * (.1 + j * .09)], fill=dark)
        d.rectangle([0, s * .85, s, s], fill=dark)
    elif kind in ("handcuffs", "bars"):
        d.rectangle([s * .12, s * .12, s * .88, s * .88], fill=(28, 30, 38))
        d.rectangle([s * .12, s * .12, s * .88, s * .88], outline=lite, width=int(s * .04))
        for k in range(6):
            x = s * (.2 + k * .12)
            d.rectangle([x, s * .12, x + s * .035, s * .88], fill=lite)
        d.rectangle([s * .12, s * .45, s * .88, s * .49], fill=lite)
    elif kind == "gavel":
        im2 = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        d2 = ImageDraw.Draw(im2)
        d2.rounded_rectangle([s * .3, s * .22, s * .7, s * .42], radius=int(s * .05), fill=lite + (255,))
        d2.rectangle([s * .47, s * .42, s * .53, s * .82], fill=lite + (255,))
        im.paste(im2.rotate(-30, resample=Image.BICUBIC), (0, 0), im2.rotate(-30, resample=Image.BICUBIC))
        d.rounded_rectangle([s * .5, s * .78, s * .9, s * .88], radius=int(s * .03), fill=lite)
    elif kind == "scale":
        d.rectangle([s * .48, s * .2, s * .52, s * .82], fill=lite)
        d.line([(s * .18, s * .3), (s * .82, s * .3)], fill=lite, width=int(s * .03))
        for cx, dy in ((s * .24, .06), (s * .76, -.02)):
            d.line([(cx, s * .3), (cx - s * .1, s * (.55 + dy))], fill=lite, width=2)
            d.line([(cx, s * .3), (cx + s * .1, s * (.55 + dy))], fill=lite, width=2)
            d.chord([cx - s * .13, s * (.48 + dy), cx + s * .13, s * (.62 + dy)], 0, 180, fill=lite)
        d.rectangle([s * .34, s * .82, s * .66, s * .87], fill=lite)
    elif kind == "dice":
        for (cx, cy, sz, ang, n) in ((.38, .55, .34, -14, 5), (.66, .42, .28, 18, 3)):
            t = Image.new("RGBA", (int(s * sz), int(s * sz)), (0, 0, 0, 0))
            dt = ImageDraw.Draw(t)
            w_ = t.width
            dt.rounded_rectangle([0, 0, w_ - 1, w_ - 1], radius=int(w_ * .18), fill=lite + (255,))
            pips = {3: [(.25, .25), (.5, .5), (.75, .75)],
                    5: [(.25, .25), (.75, .25), (.5, .5), (.25, .75), (.75, .75)]}[n]
            for px, py in pips:
                r = w_ * .09
                dt.ellipse([px * w_ - r, py * w_ - r, px * w_ + r, py * w_ + r], fill=dark + (255,))
            t = t.rotate(ang, resample=Image.BICUBIC, expand=True)
            im.paste(t, (int(s * cx - t.width / 2), int(s * cy - t.height / 2)), t)
        d = ImageDraw.Draw(im)
        d.rectangle([0, s * .86, s, s], fill=dark)
    elif kind == "envelope_cash":
        d.rectangle([s * .16, s * .3, s * .84, s * .74], fill=lite)
        d.polygon([(s * .16, s * .3), (s * .5, s * .54), (s * .84, s * .3)], fill=(120, 128, 138))
        for k in range(3):
            d.rectangle([s * (.24 + k * .04), s * (.18 + k * .03), s * (.62 + k * .04), s * (.34 + k * .03)],
                        fill=(110, 130, 110), outline=dark, width=2)
        d.rectangle([s * .16, s * .3, s * .84, s * .74], outline=dark, width=3)
        d.rectangle([0, s * .86, s, s], fill=dark)
    elif kind == "building":
        d.rectangle([s * .22, s * .16, s * .78, s * .86], fill=lite)
        d.polygon([(s * .18, s * .18), (s * .5, s * .06), (s * .82, s * .18)], fill=lite)
        for r in range(6):
            for c in range(4):
                x, y = s * (.28 + c * .12), s * (.24 + r * .1)
                d.rectangle([x, y, x + s * .07, y + s * .06], fill=dark)
        d.rectangle([s * .44, s * .74, s * .56, s * .86], fill=dark)
        d.rectangle([0, s * .86, s, s], fill=dark)
    elif kind == "car":
        d.rounded_rectangle([s * .1, s * .5, s * .9, s * .7], radius=int(s * .06), fill=lite)
        d.polygon([(s * .26, s * .5), (s * .36, s * .34), (s * .66, s * .34), (s * .76, s * .5)], fill=lite)
        d.polygon([(s * .32, s * .49), (s * .39, s * .38), (s * .49, s * .38), (s * .49, s * .49)], fill=dark)
        d.polygon([(s * .53, s * .49), (s * .53, s * .38), (s * .63, s * .38), (s * .7, s * .49)], fill=dark)
        for cx in (.27, .73):
            d.ellipse([s * (cx - .09), s * .6, s * (cx + .09), s * .78], fill=dark)
            d.ellipse([s * (cx - .04), s * .65, s * (cx + .04), s * .73], fill=lite)
        d.rectangle([0, s * .8, s, s], fill=dark)
    elif kind == "phone":
        d.rounded_rectangle([s * .32, s * .12, s * .68, s * .88], radius=int(s * .06), fill=dark)
        d.rounded_rectangle([s * .35, s * .18, s * .65, s * .8], radius=int(s * .02), fill=lite)
        for k in range(4):
            y = s * (.24 + k * .13)
            d.rounded_rectangle([s * (.38 if k % 2 else .45), y, s * (.55 if k % 2 else .62), y + s * .08],
                                radius=int(s * .02), fill=(90, 100, 115) if k % 2 else (70, 120, 90))
    elif kind == "chart":
        d.rectangle([s * .1, s * .1, s * .9, s * .9], fill=(150, 158, 168))
        for k, hh in enumerate((.3, .45, .38, .62, .72)):
            x = s * (.18 + k * .14)
            d.rectangle([x, s * (.84 - hh), x + s * .09, s * .84], fill=dark)
        d.line([(s * .15, s * .84), (s * .86, s * .84)], fill=dark, width=3)
    elif kind == "factory":
        d.rectangle([s * .1, s * .5, s * .9, s * .86], fill=lite)
        for k in range(3):
            x = s * (.1 + k * .27)
            d.polygon([(x, s * .5), (x + s * .27, s * .36), (x + s * .27, s * .5)], fill=lite)
        d.rectangle([s * .7, s * .18, s * .78, s * .5], fill=lite)
        for k in range(3):
            d.ellipse([s * (.66 + k * .05), s * (.1 - k * .03), s * (.8 + k * .06), s * (.2 - k * .03)],
                      fill=(110, 118, 128))
        d.rectangle([0, s * .86, s, s], fill=dark)
    elif kind == "ship":
        d.rectangle([0, s * .7, s, s], fill=(50, 62, 80))
        d.polygon([(s * .12, s * .58), (s * .88, s * .58), (s * .76, s * .74), (s * .22, s * .74)], fill=lite)
        d.rectangle([s * .3, s * .42, s * .66, s * .58], fill=lite)
        d.rectangle([s * .46, s * .26, s * .54, s * .42], fill=lite)
    elif kind == "money":
        for k in range(5):
            y = s * (.6 - k * .07)
            d.rectangle([s * (.18 + k * .02), y, s * (.82 - k * .02), y + s * .1], fill=(110, 132, 110), outline=dark,
                        width=2)
            d.ellipse([s * .44, y + s * .015, s * .56, y + s * .085], outline=dark, width=2)
        d.rectangle([0, s * .86, s, s], fill=dark)
    elif kind == "document":
        for k in range(3):
            x0, y0 = s * (.2 + k * .06), s * (.16 + k * .05)
            d.rectangle([x0, y0, x0 + s * .5, y0 + s * .62], fill=lite, outline=dark, width=2)
        for k in range(8):
            y = s * (.36 + k * .055)
            d.line([(s * .38, y), (s * .78, y)], fill=dark, width=2)
    elif kind not in ("silhouette",):
        cx = s / 2
        d.ellipse([cx - s * .16, s * .2, cx + s * .16, s * .52], fill=dark)
        d.rounded_rectangle([cx - s * .34, s * .55, cx + s * .34, s * 1.1], radius=int(s * .18), fill=dark)
    # hạt phim, mờ, tối góc
    a = np.array(im, np.float32)
    a += rng.normal(0, 9, a.shape)
    yy, xx = np.mgrid[0:s, 0:s] / s - 0.5
    a *= (1 - 0.9 * (xx ** 2 + yy ** 2))[..., None]
    gray = a.mean(2, keepdims=True)
    a = gray * np.array([0.92, 0.98, 1.06]) * 0.8 + a * 0.2
    im = Image.fromarray(a.clip(0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(s / 400))
    return im


def load_picture(path, w, h):
    """Ảnh của anh (hoặc ảnh minh hoạ AI): cắt vừa khung w x h."""
    try:
        im = Image.open(path).convert("RGB")
    except Exception:  # noqa: BLE001
        return None
    iw, ih = im.size
    sc = max(w / iw, h / ih)
    im = im.resize((max(1, int(iw * sc)), max(1, int(ih * sc))), Image.LANCZOS)
    x0, y0 = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((x0, y0, x0 + w, y0 + h))


def picture(p, w, h, rng):
    if p.get("image") and os.path.exists(p["image"]):
        im = load_picture(p["image"], w, h)
        if im is not None:
            return im
    a = art(p.get("art", "silhouette"), max(w, h), rng)
    return a.resize((w, h)) if a.size != (w, h) else a


# ---------- đạo cụ ----------

def polaroid(p, seed):
    rng = rng_for(seed)
    img = paper(9, 10.8, (236, 232, 222), rng, age=0.4)
    s = int(7.8 * PX)
    img.paste(picture(p, s, s, rng), (int(0.6 * PX), int(0.6 * PX)))
    d = ImageDraw.Draw(img)
    cap = p.get("caption", "")
    if cap:
        f = fit_font(d, cap, "hand", 7.8 * PX, int(0.85 * PX))
        lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(lay).text((img.width / 2, 9.65 * PX), cap, font=f, fill=(25, 30, 60, 255), anchor="mm")
        img = ink(img, lay, 0.9, rng, 0.15)
    return img, 9, 10.8


def note(p, seed):
    rng = rng_for(seed)
    small = p.get("small")
    w, h = (11, 7.5) if small else (16, 11)
    img = paper(w, h, (240, 228, 170) if not small else (236, 236, 228), rng, age=0.45)
    d = ImageDraw.Draw(img)
    for k in range(1, int(h / 0.8)):
        y = int((1.6 + k * 0.8) * PX)
        if y < h * PX - 10:
            d.line([(0, y), (w * PX, y)], fill=(150, 170, 200, 255), width=2)
    d.line([(int(1.4 * PX), 0), (int(1.4 * PX), h * PX)], fill=(200, 120, 120, 255), width=2)
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dl = ImageDraw.Draw(lay)
    title = p.get("title", "")
    if p.get("big_question"):
        f = font("sansb", int(h * 0.55 * PX))
        dl.text((w * PX * 0.86, h * PX * 0.55), "?", font=f, fill=(170, 25, 30, 255), anchor="mm")
        f2 = fit_font(dl, "\n".join(p.get("lines", [])), "hand", w * PX * 0.6, int(1.25 * PX))
        for i, ln in enumerate(p.get("lines", [])):
            dl.text((1.8 * PX, (2.6 + i * 1.6) * PX), ln, font=f2, fill=(20, 25, 70, 255), anchor="lm")
    else:
        if title:
            ft = fit_font(dl, title, "monob", (w - 2.4) * PX, int((0.9 if small else 1.15) * PX))
            dl.text((1.9 * PX, 1.0 * PX), title, font=ft, fill=(150, 20, 25, 255), anchor="lm")
        lines = p.get("lines", [])
        f = fit_font(dl, "\n".join(lines), "hand", (w - 2.6) * PX, int((0.95 if small else 1.05) * PX))
        for i, ln in enumerate(lines):
            dl.text((1.9 * PX, (2.4 + i * 1.6 + (0 if small else 0.0)) * PX - (0.4 * PX if small else 0)), ln, font=f,
                    fill=(20, 25, 70, 255), anchor="lm")
    img = ink(img, lay, 0.93, rng, 0.2)
    pin(img, (w * PX * 0.88, 0.5 * PX), rng)
    return img, w, h


def pin(img, xy, rng, color=(190, 30, 30)):
    d = ImageDraw.Draw(img)
    x, y = xy
    r = 0.32 * PX
    d.ellipse([x - r + 5, y - r + 7, x + r + 5, y + r + 7], fill=(0, 0, 0, 90))
    d.ellipse([x - r, y - r, x + r, y + r], fill=color + (255,))
    d.ellipse([x - r * .45, y - r * .6, x + r * .05, y - r * .1], fill=(255, 190, 190, 255))


def typewriter(p, seed, nchars=None):
    rng = rng_for(seed)
    w, h = 20, 13
    img = paper(w, h, (238, 234, 224), rng, age=0.25)
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    text = p["text"]
    lines = text.split("\n")
    f = fit_font(d, text, "monob", (w - 2.6) * PX, int(1.6 * PX))
    shown = text if nchars is None else text[:nchars]
    lh = f.size * 1.5
    y = 1.1 * PX + (h * PX - 1.1 * PX - lh * (len(lines) - 1)) / 2
    k = 0
    cx, cy = 1.5 * PX, y
    for ln in lines:
        part = shown[k:k + len(ln)]
        if part:
            d.text((1.5 * PX, y), part, font=f, fill=(22, 22, 26, 255), anchor="lm")
        cx, cy = 1.5 * PX + d.textlength(part, font=f), y
        k += len(ln) + 1
        if k > len(shown):
            break
        y += lh
    if nchars is not None and nchars < len(text) + 8:
        d.rectangle([cx + 4, cy - f.size * .45, cx + 4 + f.size * .55, cy + f.size * .45], fill=(22, 22, 26, 255))
    img = ink(img, lay, 0.96, rng_for(seed + "i"), 0.25)
    # truc cuon may chu o mep tren
    d2 = ImageDraw.Draw(img)
    d2.rectangle([0, 0, w * PX, int(1.1 * PX)], fill=(26, 26, 30, 255))
    d2.rectangle([0, int(0.25 * PX), w * PX, int(0.4 * PX)], fill=(70, 70, 78, 255))
    return img, w, h


def folder(p, seed):
    rng = rng_for(seed)
    w, h = 32, 23.5
    img = paper(w, h, (200, 168, 112), rng, age=0.6, grain=0.07)
    a = np.array(img)
    tab_h = int(2.2 * PX)
    a[:tab_h, :, 3] = 0
    tab = img.crop((0, 0, int(11 * PX), tab_h))
    img = Image.fromarray(a, "RGBA")
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([int(1.5 * PX), 0, int(12 * PX), tab_h + 30], radius=int(0.6 * PX), fill=(196, 163, 108, 255))
    d.line([(0, tab_h), (w * PX, tab_h)], fill=(150, 120, 80, 255), width=3)
    # nhan giay dan
    lx0, ly0, lx1, ly1 = int(3 * PX), int(5 * PX), int(25 * PX), int(15.5 * PX)
    lab = paper((lx1 - lx0) / PX, (ly1 - ly0) / PX, (236, 230, 214), rng, age=0.3)
    img.alpha_composite(lab, (lx0, ly0))
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dl = ImageDraw.Draw(lay)
    ft = fit_font(dl, p.get("label", ""), "monob", (lx1 - lx0) - 1.6 * PX, int(1.6 * PX))
    dl.text((lx0 + 0.8 * PX, ly0 + 1.4 * PX), p.get("label", ""), font=ft, fill=(25, 25, 30, 255), anchor="lm")
    dl.line([(lx0 + 0.8 * PX, ly0 + 2.6 * PX), (lx1 - 0.8 * PX, ly0 + 2.6 * PX)], fill=(25, 25, 30, 255), width=3)
    lines = p.get("lines", [])
    f = fit_font(dl, "\n".join(lines), "monob", (lx1 - lx0) - 1.6 * PX, int(1.25 * PX))
    for i, ln in enumerate(lines):
        dl.text((lx0 + 0.8 * PX, ly0 + (4.0 + i * 1.9) * PX), ln, font=font("monob", f.size),
                fill=(25, 25, 30, 255), anchor="lm")
    img = ink(img, lay, 0.94, rng, 0.35)
    if p.get("stamp"):
        sl = stamp_layer((int(12 * PX), int(6 * PX)), p["stamp"], rng)
        full = Image.new("RGBA", img.size, (0, 0, 0, 0))
        full.alpha_composite(sl, (int(18.5 * PX), int(15.5 * PX)))
        img = ink(img, full, 0.85, rng, 0.5)
    return img, w, h


def calendar(p, seed):
    rng = rng_for(seed)
    w, h = 15, 18
    img = paper(w, h, (238, 236, 230), rng, age=0.35)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w * PX, int(3.2 * PX)], fill=(160, 28, 34, 255))
    for k in range(6):
        x = (1.6 + k * 2.4) * PX
        d.ellipse([x - 9, 0.7 * PX - 9, x + 9, 0.7 * PX + 9], fill=(30, 30, 34, 255))
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dl = ImageDraw.Draw(lay)
    big = p.get("big", "")
    fb = fit_font(dl, big, "serifb", (w - 2) * PX, int(5.2 * PX))
    dl.text((w * PX / 2, 7.6 * PX), big, font=fb, fill=(28, 28, 32, 255), anchor="mm")
    small = p.get("small", "")
    fs = fit_font(dl, small, "monob", (w - 2) * PX, int(1.15 * PX))
    for i, ln in enumerate(small.split("\n")):
        dl.text((w * PX / 2, (12.4 + i * 1.6) * PX), ln, font=fs, fill=(40, 40, 46, 255), anchor="mm")
    img = ink(img, lay, 0.95, rng, 0.25)
    d = ImageDraw.Draw(img)
    f2 = font("sansb", int(1.3 * PX))
    d.text((w * PX / 2, 2.0 * PX), "LỊCH", font=f2, fill=(245, 230, 220, 255), anchor="mm")
    return img, w, h


def document(p, seed, stamped=True):
    rng = rng_for(seed)
    w, h = 21, 29.7
    img = paper(w, h, (240, 238, 232), rng, age=0.35)
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dl = ImageDraw.Draw(lay)
    title = p.get("title", "")
    ft = fit_font(dl, title, "serifb", (w - 3) * PX, int(1.7 * PX))
    dl.text((w * PX / 2, 3.4 * PX), title, font=ft, fill=(20, 20, 26, 255), anchor="mm")
    if p.get("date"):
        dl.text((w * PX / 2, 5.4 * PX), "Ngày " + p["date"], font=font("mono", int(1.0 * PX)), fill=(40, 40, 46, 255), anchor="mm")
    dl.line([(3 * PX, 6.6 * PX), ((w - 3) * PX, 6.6 * PX)], fill=(40, 40, 46, 255), width=3)
    lines = p.get("lines", [])
    # chu ro, to: font co chan dam, xuong dong thay vi thu nho qua muc
    f = font("serifb", int(1.25 * PX))
    y = 8.6 * PX
    for ln in lines:
        for k, part in enumerate(wrap(dl, ln, f, (w - 4) * PX)):
            dl.text((2 * PX + (0.8 * PX if k else 0), y), part, font=f, fill=(25, 25, 30, 255), anchor="lm")
            y += 1.6 * PX
        y += 0.45 * PX
    text_end = y
    # dong chu mo (gia lap van ban, khong doc duoc)
    y += 0.8 * PX
    while y < (h - 9) * PX:
        L = rng.uniform(0.55, 1.0) * (w - 4) * PX
        x = 2 * PX
        while x < 2 * PX + L:
            wl = rng.uniform(0.4, 1.6) * PX
            dl.rectangle([x, y - 0.13 * PX, min(x + wl, 2 * PX + L), y + 0.13 * PX], fill=(120, 120, 128, 140))
            x += wl + 0.28 * PX
        y += 0.95 * PX
    img = ink(img, lay, 0.92, rng, 0.3)
    if p.get("stamp") and stamped:
        sl = stamp_layer((int(17 * PX), int(9 * PX)), p["stamp"], rng, angle=-12, sub=p.get("stamp_sub"))
        full = Image.new("RGBA", img.size, (0, 0, 0, 0))
        full.alpha_composite(sl, (int(2 * PX), int(min(h - 9.5, max(18.0, text_end / PX + 0.3)) * PX)))
        img = ink(img, full, 0.9, rng_for(seed + "st"), 0.45)
    return img, w, h


def verdict(p, seed, stamped=True):
    q = dict(p)
    return document(q, seed, stamped)


def envelope(p, seed):
    rng = rng_for(seed)
    w, h = 25, 16.5
    img = paper(w, h, (186, 150, 100), rng, age=0.55, grain=0.08)
    d = ImageDraw.Draw(img)
    c = (150, 116, 74, 255)
    d.line([(0, 0), (w * PX / 2, h * PX * 0.5), (w * PX, 0)], fill=c, width=4)
    d.line([(0, h * PX), (w * PX * 0.42, h * PX * 0.55)], fill=c, width=3)
    d.line([(w * PX, h * PX), (w * PX * 0.58, h * PX * 0.55)], fill=c, width=3)
    lx0, ly0 = int(4.5 * PX), int(8.2 * PX)
    lab = paper(16, 6.8, (238, 232, 216), rng, age=0.3)
    img.alpha_composite(lab, (lx0, ly0))
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dl = ImageDraw.Draw(lay)
    ft = fit_font(dl, p.get("title", ""), "monob", 14.5 * PX, int(1.25 * PX))
    dl.text((lx0 + 0.7 * PX, ly0 + 1.2 * PX), p.get("title", ""), font=ft, fill=(25, 25, 30, 255), anchor="lm")
    lines = p.get("lines", [])
    f = fit_font(dl, "\n".join(lines), "monob", 14.5 * PX, int(1.0 * PX))
    for i, ln in enumerate(lines):
        dl.text((lx0 + 0.7 * PX, ly0 + (3.2 + i * 1.6) * PX), ln, font=f, fill=(30, 30, 36, 255), anchor="lm")
    img = ink(img, lay, 0.94, rng, 0.3)
    sl = stamp_layer((int(8 * PX), int(4 * PX)), "MẬT", rng, angle=8)
    full = Image.new("RGBA", img.size, (0, 0, 0, 0))
    full.alpha_composite(sl, (int(16 * PX), int(1.5 * PX)))
    img = ink(img, full, 0.8, rng, 0.5)
    return img, w, h


def stamps(p, seed):
    rng = rng_for(seed)
    w, h = 26, 19
    img = paper(w, h, (236, 234, 226), rng, age=0.35)
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dl = ImageDraw.Draw(lay)
    ft = fit_font(dl, p.get("title", ""), "monob", (w - 3) * PX, int(1.5 * PX))
    dl.text((1.5 * PX, 1.7 * PX), p.get("title", ""), font=ft, fill=(25, 25, 30, 255), anchor="lm")
    img = ink(img, lay, 0.95, rng, 0.3)
    n = int(p.get("count", 8))
    cols = 4
    for i in range(n):
        r, c = divmod(i, cols)
        x = (1.2 + c * 6.1 + rng.uniform(-0.4, 0.4)) * PX
        y = (3.6 + r * 7.2 + rng.uniform(-0.4, 0.4)) * PX
        sl = stamp_layer((int(5.6 * PX), int(5.6 * PX)), "GIẢ", rng, shape="round", sub=f"số {i + 1}")
        full = Image.new("RGBA", img.size, (0, 0, 0, 0))
        full.alpha_composite(sl, (int(x), int(y)))
        img = ink(img, full, 0.82, rng_for(f"{seed}{i}"), 0.55)
    return img, w, h


def clipping(p, seed):
    rng = rng_for(seed)
    w, h = 24, 17
    img = paper(w, h, (222, 216, 196), rng, age=0.55, grain=0.06)
    a = np.array(img)
    # mep xe rach
    hh, ww = a.shape[:2]
    for side in range(4):
        n = ww if side < 2 else hh
        prof = (noise(1, n, 9, rng)[0] * 0.5 + noise(1, n, 40, rng)[0] * 0.5) * 0.55 * PX
        for i in range(n):
            k = int(prof[i])
            if side == 0:
                a[:k, i, 3] = 0
            elif side == 1:
                a[hh - k:, i, 3] = 0
            elif side == 2:
                a[i, :k, 3] = 0
            else:
                a[i, ww - k:, 3] = 0
    img = Image.fromarray(a, "RGBA")
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dl = ImageDraw.Draw(lay)
    hd = p.get("headline", "")
    fh = fit_font(dl, hd, "serifb", (w - 2.4) * PX, int(2.2 * PX))
    dl.text((1.2 * PX, 2.3 * PX), hd, font=fh, fill=(18, 18, 20, 255), anchor="lm")
    sub = p.get("sub", "")
    fs = fit_font(dl, sub, "serif", (w - 2.4) * PX, int(0.85 * PX))
    dl.text((1.2 * PX, 4.2 * PX), sub, font=fs, fill=(30, 30, 34, 255), anchor="lm")
    dl.line([(1.2 * PX, 5.0 * PX), ((w - 1.2) * PX, 5.0 * PX)], fill=(30, 30, 34, 255), width=2)
    # anh tu ve + cot chu mo
    ph = art("gavel", int(8.5 * PX), rng)
    lay.paste(ph.convert("RGBA"), (int(1.2 * PX), int(5.7 * PX)))
    for col in range(2):
        x0 = (10.4 + col * 6.6) * PX
        y = 6.0 * PX
        while y < (h - 1.4) * PX:
            L = rng.uniform(0.7, 1.0) * 6.0 * PX
            dl.rectangle([x0, y - 0.1 * PX, x0 + L, y + 0.1 * PX], fill=(70, 70, 76, 170))
            y += 0.62 * PX
    for y in np.arange(14.9, h - 1.4, 0.62):
        dl.rectangle([1.2 * PX, y * PX - 0.1 * PX, 9.6 * PX, y * PX + 0.1 * PX], fill=(70, 70, 76, 170))
    img = ink(img, lay, 0.9, rng, 0.25)
    return img, w, h


def board(p, seed):
    rng = rng_for(seed)
    w, h = 60, 42
    wpx, hpx = int(w * PX), int(h * PX)
    base = np.array([150, 112, 72], np.float32)
    n = noise(hpx, wpx, 3, rng) * 0.6 + noise(hpx, wpx, 30, rng) * 0.4
    cork = base[None, None] * (0.7 + 0.5 * n[..., None])
    speck = rng.random((hpx, wpx)) > 0.985
    cork[speck] *= 0.55
    img = Image.fromarray(np.dstack([cork.clip(0, 255), np.full((hpx, wpx), 255)]).astype(np.uint8), "RGBA")
    d = ImageDraw.Draw(img)
    fw = int(1.6 * PX)
    d.rectangle([0, 0, wpx, hpx], outline=(70, 46, 28, 255), width=fw)
    d.rectangle([fw, fw, wpx - fw, hpx - fw], outline=(40, 26, 16, 255), width=4)
    # ghi chu trung tam + cac nhanh
    centre = (w * 0.5, h * 0.5)
    items = p.get("items", [])
    spots = [(w * 0.2, h * 0.2), (w * 0.8, h * 0.22), (w * 0.5, h * 0.83), (w * 0.17, h * 0.8), (w * 0.83, h * 0.8)]
    pins = []
    cards = [(p.get("center", ""), centre, True)] + [(t, spots[i], False) for i, t in enumerate(items[:5])]
    for txt, (cx, cy), main in cards:
        cw, ch = (22, 9.5) if main else (17, 7.5)
        card = paper(cw, ch, (238, 232, 210) if main else (240, 228, 170), rng, age=0.4)
        cl = Image.new("RGBA", card.size, (0, 0, 0, 0))
        dc = ImageDraw.Draw(cl)
        f = fit_font(dc, txt, "sansb", (cw - 1.6) * PX, int((2.6 if main else 2.0) * PX))
        dc.text((card.width / 2, card.height / 2 + 0.3 * PX), txt, font=f,
                fill=(150, 20, 25, 255) if main else (25, 25, 30, 255), anchor="mm")
        card = ink(card, cl, 0.95, rng, 0.25)
        ang = float(rng.uniform(-6, 6))
        card = card.rotate(ang, resample=Image.BICUBIC, expand=True)
        sh = Image.new("RGBA", card.size, (0, 0, 0, 0))
        sh.putalpha(card.getchannel("A").point(lambda v: int(v * 0.55)).filter(ImageFilter.GaussianBlur(10)))
        ox, oy = int(cx * PX - card.width / 2), int(cy * PX - card.height / 2)
        img.alpha_composite(sh, (ox + 12, oy + 16))
        img.alpha_composite(card, (ox, oy))
        pins.append((cx * PX, (cy - ch / 2 + 0.7) * PX))
    # chi do
    d = ImageDraw.Draw(img)
    c0 = pins[0]
    for pp in pins[1:]:
        pts = []
        for t in np.linspace(0, 1, 30):
            x = c0[0] + (pp[0] - c0[0]) * t
            y = c0[1] + (pp[1] - c0[1]) * t + math.sin(t * math.pi) * 0.9 * PX
            pts.append((x, y))
        d.line([(x + 10, y + 14) for x, y in pts], fill=(0, 0, 0, 80), width=int(0.16 * PX))
        d.line(pts, fill=(185, 22, 28, 255), width=int(0.14 * PX))
    for pp in pins:
        pin(img, pp, rng)
    return img, w, h


def scrap(seed):
    """Giay trang tri (khong chu doc duoc)."""
    rng = rng_for(seed)
    kind = int(rng.integers(0, 3))
    if kind == 0:
        w, h = 21, 29.7
        img = paper(w, h, (226, 224, 216), rng, age=0.5)
    elif kind == 1:
        w, h = 14, 9.5
        img = paper(w, h, (232, 224, 190), rng, age=0.5)
    else:
        w, h = 18, 12
        img = paper(w, h, (205, 192, 160), rng, age=0.7)
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    y = 2.2 * PX
    while y < (h - 1.5) * PX:
        L = rng.uniform(0.5, 1.0) * (w - 3) * PX
        x = 1.5 * PX
        while x < 1.5 * PX + L:
            wl = rng.uniform(0.3, 1.4) * PX
            d.rectangle([x, y - 0.07 * PX, min(x + wl, 1.5 * PX + L), y + 0.07 * PX], fill=(90, 90, 98, 110))
            x += wl + 0.25 * PX
        y += rng.uniform(0.6, 0.75) * PX
    img = ink(img, lay, 0.9, rng, 0.2)
    return img, w, h



# ---------- đạo cụ cho video phân tích và các kiểu dựng mới ----------

INK = (25, 25, 30, 255)
RED = (178, 24, 30, 255)


def _num(v):
    try:
        return float(str(v).replace(",", "."))
    except ValueError:
        return 0.0


def chart(p, seed, progress=1.0):
    """Biểu đồ cột hoặc đường in trên giấy; cột mọc dần theo progress (0..1)."""
    rng = rng_for(seed)
    w, h = 28, 19
    img = paper(w, h, (240, 238, 230), rng, age=0.3)
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    title = p.get("title", "")
    ft = fit_font(d, title, "sansb", (w - 3) * PX, int(1.5 * PX))
    d.text((1.4 * PX, 1.6 * PX), title, font=ft, fill=INK, anchor="lm")
    if p.get("unit"):
        d.text((1.4 * PX, 3.0 * PX), "Đơn vị: " + str(p["unit"]), font=font("sans", int(0.75 * PX)),
               fill=(70, 70, 78, 255), anchor="lm")
    labels = [str(x) for x in p.get("labels", [])][:12]
    vals = [_num(v) for v in p.get("values", [])][:len(labels)]
    x0, x1, y0, y1 = 2.6 * PX, (w - 1.4) * PX, 4.2 * PX, (h - 3.2) * PX
    for k in range(5):
        y = y1 - (y1 - y0) * k / 4
        d.line([(x0, y), (x1, y)], fill=(170, 170, 178, 255), width=2)
    d.line([(x0, y0), (x0, y1), (x1, y1)], fill=INK, width=4)
    if vals:
        vmax = max(max(vals), 1e-9) * 1.15
        n = len(vals)
        step = (x1 - x0) / n
        fl = font("sans", int(min(0.85 * PX, step * 0.42)))
        fv = font("sansb", int(min(0.85 * PX, step * 0.42)))
        pts = []
        for k, v in enumerate(vals):
            grow = float(np.clip(progress * n - k * 0.6, 0, 1)) if p.get("kind", "bar") == "bar" else 1.0
            cx = x0 + step * (k + 0.5)
            yy = y1 - (y1 - y0) * (v / vmax) * grow
            pts.append((cx, y1 - (y1 - y0) * (v / vmax)))
            if p.get("kind", "bar") == "bar":
                hl = k == p.get("highlight", -1)
                col = (178, 30, 34, 255) if hl else (52, 72, 110, 255)
                d.rectangle([cx - step * 0.32, yy, cx + step * 0.32, y1], fill=col)
                if grow >= 1:
                    d.text((cx, yy - 0.5 * PX), p.get("value_labels", [None] * n)[k] if k < len(
                        p.get("value_labels", [])) else _fmt(v), font=fv, fill=INK, anchor="ms")
            d.text((cx, y1 + 0.8 * PX), labels[k], font=fl, fill=INK, anchor="mm")
        if p.get("kind") == "line":
            m = max(2, int(len(pts) * progress + 0.999))
            d.line(pts[:m], fill=(178, 30, 34, 255), width=int(0.16 * PX), joint="curve")
            for k, (cx, cy) in enumerate(pts[:m]):
                d.ellipse([cx - 9, cy - 9, cx + 9, cy + 9], fill=(178, 30, 34, 255))
                d.text((cx, cy - 0.6 * PX), _fmt(vals[k]), font=fv, fill=INK, anchor="ms")
    if p.get("source"):
        d.text((1.4 * PX, (h - 1.0) * PX), "Nguồn: " + str(p["source"]), font=font("sans", int(0.65 * PX)),
               fill=(60, 60, 68, 255), anchor="lm")
    img = ink(img, lay, 0.95, rng, 0.15)
    return img, w, h


def _fmt(v):
    if abs(v - round(v)) < 1e-9:
        return f"{int(round(v)):,}".replace(",", ".")
    return f"{v:.1f}".replace(".", ",")


def table(p, seed, highlight=-1):
    """Bảng số liệu; dòng 'highlight' được tô bút đánh dấu vàng."""
    rng = rng_for(seed)
    headers = p.get("headers", [])
    rows = p.get("rows", [])[:10]
    ncol = max([len(headers)] + [len(r) for r in rows] + [1])
    w = 26
    h = 6.0 + 1.9 * (len(rows) + 1)
    img = paper(w, h, (241, 239, 232), rng, age=0.3)
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    ft = fit_font(d, p.get("title", ""), "sansb", (w - 3) * PX, int(1.4 * PX))
    d.text((1.4 * PX, 1.6 * PX), p.get("title", ""), font=ft, fill=INK, anchor="lm")
    x0, x1 = 1.4 * PX, (w - 1.4) * PX
    colw = (x1 - x0) / ncol
    y = 3.6 * PX
    if highlight >= 0 and highlight < len(rows):
        yh = y + 1.9 * PX * (highlight + 1)
        hl = Image.new("RGBA", img.size, (0, 0, 0, 0))
        dh = ImageDraw.Draw(hl)
        dh.rounded_rectangle([x0 - 8, yh - 0.1 * PX, x1 + 8, yh + 1.6 * PX], radius=10, fill=(250, 214, 40, 150))
        img = Image.alpha_composite(img, hl)
    fh = font("sansb", int(0.85 * PX))
    fb = font("sans", int(0.85 * PX))
    for c, t in enumerate(headers):
        d.text((x0 + colw * c + 0.3 * PX, y + 0.8 * PX), str(t), font=fit_font(d, str(t), "sansb", colw - 0.6 * PX,
                                                                                fh.size), fill=INK, anchor="lm")
    d.line([(x0, y + 1.7 * PX), (x1, y + 1.7 * PX)], fill=INK, width=4)
    for r, row in enumerate(rows):
        yy = y + 1.9 * PX * (r + 1)
        for c, t in enumerate(row[:ncol]):
            f = fit_font(d, str(t), "sans", colw - 0.6 * PX, fb.size)
            d.text((x0 + colw * c + 0.3 * PX, yy + 0.8 * PX), str(t), font=f, fill=INK, anchor="lm")
        d.line([(x0, yy + 1.7 * PX), (x1, yy + 1.7 * PX)], fill=(170, 170, 178, 255), width=2)
    if p.get("source"):
        d.text((1.4 * PX, (h - 1.0) * PX), "Nguồn: " + str(p["source"]), font=font("sans", int(0.65 * PX)),
               fill=(60, 60, 68, 255), anchor="lm")
    img = ink(img, lay, 0.95, rng, 0.15)
    return img, w, h


def cork(w, h, rng):
    wpx, hpx = int(w * PX), int(h * PX)
    base = np.array([150, 112, 72], np.float32)
    n = noise(hpx, wpx, 3, rng) * 0.6 + noise(hpx, wpx, 30, rng) * 0.4
    c = base[None, None] * (0.7 + 0.5 * n[..., None])
    c[rng.random((hpx, wpx)) > 0.985] *= 0.55
    img = Image.fromarray(np.dstack([c.clip(0, 255), np.full((hpx, wpx), 255)]).astype(np.uint8), "RGBA")
    d = ImageDraw.Draw(img)
    fw = int(1.4 * PX)
    d.rectangle([0, 0, wpx, hpx], outline=(70, 46, 28, 255), width=fw)
    d.rectangle([fw, fw, wpx - fw, hpx - fw], outline=(40, 26, 16, 255), width=4)
    return img


def _card(img, txt, cx, cy, cw, ch, rng, main=False, color=None):
    card = paper(cw, ch, color or ((238, 232, 210) if main else (240, 228, 170)), rng, age=0.4)
    cl = Image.new("RGBA", card.size, (0, 0, 0, 0))
    dc = ImageDraw.Draw(cl)
    lines = wrap(dc, txt, font("sansb", int((2.2 if main else 1.5) * PX)), (cw - 1.6) * PX)
    f = fit_font(dc, "\n".join(lines), "sansb", (cw - 1.6) * PX, int((2.2 if main else 1.5) * PX))
    lh = f.size * 1.15
    y = card.height / 2 - lh * (len(lines) - 1) / 2 + 0.2 * PX
    for ln in lines:
        dc.text((card.width / 2, y), ln, font=f, fill=RED if main else INK, anchor="mm")
        y += lh
    card = ink(card, cl, 0.95, rng, 0.25)
    card = card.rotate(float(rng.uniform(-5, 5)), resample=Image.BICUBIC, expand=True)
    sh = Image.new("RGBA", card.size, (0, 0, 0, 0))
    sh.putalpha(card.getchannel("A").point(lambda v: int(v * 0.55)).filter(ImageFilter.GaussianBlur(10)))
    ox, oy = int(cx * PX - card.width / 2), int(cy * PX - card.height / 2)
    img.alpha_composite(sh, (ox + 12, oy + 16))
    img.alpha_composite(card, (ox, oy))
    return (cx * PX, (cy - ch / 2 + 0.7) * PX)


def _string(d, a, b, sag=0.9):
    pts = []
    for t in np.linspace(0, 1, 30):
        pts.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t + math.sin(t * math.pi) * sag * PX))
    d.line([(x + 10, y + 14) for x, y in pts], fill=(0, 0, 0, 80), width=int(0.16 * PX))
    d.line(pts, fill=(185, 22, 28, 255), width=int(0.14 * PX))


def causemap(p, seed):
    """Sơ đồ nguyên nhân – hệ quả trên bảng ghim."""
    rng = rng_for(seed)
    w, h = 60, 40
    img = cork(w, h, rng)
    causes, effects = p.get("causes", [])[:4], p.get("effects", [])[:4]
    pins = []
    c0 = _card(img, p.get("center", ""), w / 2, h / 2, 18, 9, rng, main=True)
    d = ImageDraw.Draw(img)
    f = font("sansb", int(1.2 * PX))
    d.text((9 * PX, 3.6 * PX), "NGUYÊN NHÂN", font=f, fill=(245, 236, 210, 255), anchor="mm")
    d.text(((w - 9) * PX, 3.6 * PX), "HỆ QUẢ", font=f, fill=(245, 236, 210, 255), anchor="mm")
    for k, t in enumerate(causes):
        y = 8 + k * (h - 12) / max(1, len(causes) - 1) if len(causes) > 1 else h / 2
        pins.append(_card(img, t, 9.5, y, 15, 6.5, rng))
    for k, t in enumerate(effects):
        y = 8 + k * (h - 12) / max(1, len(effects) - 1) if len(effects) > 1 else h / 2
        pins.append(_card(img, t, w - 9.5, y, 15, 6.5, rng, color=(226, 236, 214)))
    d = ImageDraw.Draw(img)
    for pp in pins:
        _string(d, c0, pp, 0.6)
    for pp in [c0] + pins:
        pin(img, pp, rng)
    return img, w, h


def map_(p, seed, progress=1.0):
    """Bản đồ minh hoạ (không phải bản đồ thật): đất, sông, đường, ghim địa điểm và đường đi."""
    rng = rng_for(seed)
    w, h = 44, 30
    wpx, hpx = int(w * PX), int(h * PX)
    n = noise(hpx, wpx, int(6 * PX), rng) * 0.65 + noise(hpx, wpx, int(1.5 * PX), rng) * 0.35
    land = np.array([226, 214, 178], np.float32)
    water = np.array([160, 186, 196], np.float32)
    sea = (n < 0.36)[..., None]
    rgb = np.where(sea, water, land) * (0.9 + 0.15 * n[..., None])
    img = Image.fromarray(np.dstack([rgb.clip(0, 255), np.full((hpx, wpx), 255)]).astype(np.uint8), "RGBA")
    base = paper(w, h, (236, 228, 200), rng, age=0.5)
    img = Image.blend(img, base, 0.35)
    d = ImageDraw.Draw(img)
    for k in range(int(w // 4)):         # đường lưới kinh vĩ
        d.line([(k * 4 * PX, 0), (k * 4 * PX, hpx)], fill=(150, 140, 120, 90), width=1)
    for k in range(int(h // 4)):
        d.line([(0, k * 4 * PX), (wpx, k * 4 * PX)], fill=(150, 140, 120, 90), width=1)
    # sông
    pts = []
    x = rng.uniform(0.1, 0.3) * wpx
    for yv in np.linspace(0, hpx, 20):
        x += rng.uniform(-0.6, 0.6) * PX
        pts.append((x, yv))
    d.line(pts, fill=(120, 158, 182, 255), width=int(0.35 * PX))
    # đường
    for _ in range(5):
        a = (rng.uniform(0, wpx), rng.uniform(0, hpx))
        b = (rng.uniform(0, wpx), rng.uniform(0, hpx))
        d.line([a, b], fill=(200, 170, 120, 255), width=int(0.18 * PX))
    pins_ = p.get("pins", [])[:8]
    spots = []
    for k, pi in enumerate(pins_):
        if "x" in pi and "y" in pi:
            sx, sy = float(pi["x"]) * wpx, float(pi["y"]) * hpx
        else:
            ang = k * 2.4
            r = 0.18 + 0.22 * ((k * 0.37) % 1)
            sx, sy = (0.5 + r * math.cos(ang)) * wpx, (0.52 + r * 0.9 * math.sin(ang)) * hpx
        spots.append((sx, sy))
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dl = ImageDraw.Draw(lay)
    if p.get("route", True) and len(spots) > 1:
        seg = (len(spots) - 1) * progress
        for k in range(len(spots) - 1):
            u = float(np.clip(seg - k, 0, 1))
            if u <= 0:
                break
            a, b = spots[k], spots[k + 1]
            e = (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u)
            nd = int(max(2, math.dist(a, e) / (0.6 * PX)))
            for j in range(nd):
                if j % 2 == 0:
                    t0, t1 = j / nd, (j + 1) / nd
                    dl.line([(a[0] + (e[0] - a[0]) * t0, a[1] + (e[1] - a[1]) * t0),
                             (a[0] + (e[0] - a[0]) * t1, a[1] + (e[1] - a[1]) * t1)], fill=(178, 24, 30, 255),
                            width=int(0.22 * PX))
    f = font("sansb", int(1.05 * PX))
    for k, (pi, (sx, sy)) in enumerate(zip(pins_, spots)):
        name = str(pi.get("name", ""))
        tw = dl.textlength(name, font=f)
        dl.rounded_rectangle([sx + 0.6 * PX, sy - 0.75 * PX, sx + 1.4 * PX + tw, sy + 0.75 * PX], radius=8,
                             fill=(250, 246, 232, 235), outline=(40, 40, 46, 255), width=2)
        dl.text((sx + 1.0 * PX, sy), name, font=f, fill=INK, anchor="lm")
    img = ink(img, lay, 0.96, rng, 0.1)
    for sx, sy in spots:
        pin(img, (sx, sy), rng)
    d = ImageDraw.Draw(img)
    if p.get("title"):
        ft = fit_font(d, p["title"], "serifb", (w - 6) * PX, int(1.8 * PX))
        tw = d.textlength(p["title"], font=ft)
        d.rectangle([1.2 * PX, 1.0 * PX, 2.6 * PX + tw, 3.4 * PX], fill=(244, 238, 220, 240), outline=INK, width=3)
        d.text((1.9 * PX, 2.2 * PX), p["title"], font=ft, fill=INK, anchor="lm")
    # la bàn
    cx, cy, r = (w - 3) * PX, (h - 3.4) * PX, 1.6 * PX
    d.polygon([(cx, cy - r), (cx + r * 0.25, cy), (cx, cy + r), (cx - r * 0.25, cy)], fill=(60, 50, 40, 255))
    d.text((cx, cy - r - 0.4 * PX), "B", font=font("sansb", int(0.8 * PX)), fill=INK, anchor="ms")
    return img, w, h


def timeline(p, seed, progress=1.0):
    """Dòng thời gian dài nhiều mốc; các mốc hiện dần theo progress."""
    rng = rng_for(seed)
    ev = p.get("events", [])[:10]
    n = max(1, len(ev))
    w = max(34, 9 * n + 4)
    h = 14
    img = paper(w, h, (238, 232, 214), rng, age=0.45)
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    if p.get("title"):
        ft = fit_font(d, p["title"], "sansb", (w - 3) * PX, int(1.3 * PX))
        d.text((1.4 * PX, 1.4 * PX), p["title"], font=ft, fill=INK, anchor="lm")
    y = 6.0 * PX
    x0, x1 = 2.0 * PX, (w - 2.0) * PX
    shown = progress * n
    xe = x0 + (x1 - x0) * min(1.0, progress * 1.05)
    d.line([(x0, y), (xe, y)], fill=INK, width=int(0.14 * PX))
    fd = font("sansb", int(1.2 * PX))
    for k, e in enumerate(ev):
        if k > shown:
            break
        x = x0 + (x1 - x0) * (k + 0.5) / n
        d.ellipse([x - 0.45 * PX, y - 0.45 * PX, x + 0.45 * PX, y + 0.45 * PX], fill=RED)
        d.text((x, y - 1.1 * PX), str(e.get("date", "")), font=fit_font(d, str(e.get("date", "")), "sansb",
                                                                            8 * PX, fd.size), fill=RED, anchor="ms")
        lines = wrap(d, str(e.get("text", "")), font("hand", int(1.0 * PX)), 8.2 * PX)[:4]
        for j, ln in enumerate(lines):
            d.text((x, y + (1.6 + j * 1.25) * PX), ln, font=font("hand", int(1.0 * PX)), fill=(20, 25, 70, 255),
                   anchor="mm")
    img = ink(img, lay, 0.95, rng, 0.2)
    return img, w, h


def compare(p, seed):
    """Thẻ so sánh hai cột."""
    rng = rng_for(seed)
    w, h = 30, 19
    img = paper(w, h, (240, 238, 230), rng, age=0.3)
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    d.line([(w * PX / 2, 1.2 * PX), (w * PX / 2, (h - 1.2) * PX)], fill=INK, width=4)
    for side, key, lk, col in ((0, "left", "left_lines", (40, 70, 120, 255)), (1, "right", "right_lines", RED)):
        cx = w * PX * (0.25 + 0.5 * side)
        f = fit_font(d, str(p.get(key, "")), "sansb", (w / 2 - 2.4) * PX, int(1.8 * PX))
        d.text((cx, 2.4 * PX), str(p.get(key, "")), font=f, fill=col, anchor="mm")
        lines = p.get(lk, [])[:6]
        fl = fit_font(d, "\n".join(map(str, lines)) or "x", "sans", (w / 2 - 2.6) * PX, int(1.1 * PX))
        y = 5.0 * PX
        for ln in lines:
            for part in wrap(d, str(ln), fl, (w / 2 - 2.6) * PX):
                d.text((cx - (w / 4 - 1.3) * PX, y), part, font=fl, fill=INK, anchor="lm")
                y += fl.size * 1.35
            y += 0.3 * PX
    img = ink(img, lay, 0.95, rng, 0.15)
    return img, w, h


def screen(p, seed, progress=1.0):
    """Màn hình máy tính: tin nhắn, giao dịch, trang web hoặc biểu đồ. (Đạo cụ tự phát sáng.)"""
    rng = rng_for(seed)
    w, h = 40, 27
    wpx, hpx = int(w * PX), int(h * PX)
    img = Image.new("RGBA", (wpx, hpx), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, wpx - 1, hpx - 1], radius=int(1.0 * PX), fill=(22, 23, 27, 255))
    sx0, sy0, sx1, sy1 = int(1.1 * PX), int(1.1 * PX), wpx - int(1.1 * PX), hpx - int(1.6 * PX)
    kind = p.get("kind", "chat")
    bg = (236, 239, 244) if kind in ("web", "bank") else (18, 22, 30)
    scr = Image.new("RGBA", (sx1 - sx0, sy1 - sy0), bg + (255,))
    ds = ImageDraw.Draw(scr)
    W2, H2 = scr.size
    ds.rectangle([0, 0, W2, int(1.6 * PX)], fill=(40, 46, 60, 255))
    ds.text((0.8 * PX, 0.8 * PX), str(p.get("title", "")), font=font("sansb", int(0.8 * PX)),
            fill=(235, 238, 245, 255), anchor="lm")
    items = p.get("items", [])
    n_show = max(1, int(round(len(items) * progress + 0.49))) if items else 0
    y = 2.4 * PX
    fb = font("sans", int(0.95 * PX))
    if kind == "chat":
        whos = []
        for it in items[:n_show][:9]:
            who = str(it.get("who", ""))
            if who not in whos:
                whos.append(who)
            right = whos.index(who) % 2 == 1
            lines = wrap(ds, str(it.get("text", "")), fb, W2 * 0.55)[:4]
            bw = max(ds.textlength(ln, font=fb) for ln in lines) + 1.2 * PX
            bh = len(lines) * fb.size * 1.3 + 1.0 * PX
            x = W2 - bw - 0.8 * PX if right else 0.8 * PX
            ds.text((x + (bw if right else 0), y), who, font=font("sans", int(0.6 * PX)),
                    fill=(150, 160, 175, 255), anchor="rs" if right else "ls")
            ds.rounded_rectangle([x, y + 0.2 * PX, x + bw, y + 0.2 * PX + bh], radius=int(0.5 * PX),
                                 fill=(46, 120, 230, 255) if right else (52, 58, 72, 255))
            for j, ln in enumerate(lines):
                ds.text((x + 0.6 * PX, y + 0.7 * PX + j * fb.size * 1.3), ln, font=fb, fill=(245, 246, 250, 255),
                        anchor="lt")
            y += bh + 1.3 * PX
            if y > H2 - 2 * PX:
                break
    elif kind == "bank":
        hdr = p.get("headers") or ["Ngày", "Nội dung", "Số tiền"]
        cw = [0.22, 0.5, 0.28]
        x = 0.8 * PX
        for c, t in enumerate(hdr[:3]):
            ds.text((x + W2 * sum(cw[:c]), y), str(t), font=font("sansb", int(0.85 * PX)), fill=(40, 46, 60, 255),
                    anchor="lm")
        y += 1.3 * PX
        for it in items[:n_show][:10]:
            vals = [it.get("date", ""), it.get("text", ""), it.get("amount", "")]
            neg = str(vals[2]).strip().startswith("-")
            for c, t in enumerate(vals):
                f = fit_font(ds, str(t), "sans", W2 * cw[c] - 0.8 * PX, int(0.9 * PX))
                ds.text((x + W2 * sum(cw[:c]), y), str(t), font=f,
                        fill=((190, 30, 34, 255) if neg else (20, 120, 60, 255)) if c == 2 else (30, 34, 44, 255),
                        anchor="lm")
            y += 1.45 * PX
            ds.line([(x, y - 0.7 * PX), (W2 - x, y - 0.7 * PX)], fill=(200, 205, 215, 255), width=1)
    elif kind == "chart":
        sub, sw, sh = chart(dict(p, title=p.get("chart_title", "")), seed + "c", progress)
        sub = sub.resize((int(W2 * 0.92), int(W2 * 0.92 * sh / sw)))
        scr.alpha_composite(sub, ((W2 - sub.width) // 2, int(2.0 * PX)))
    else:  # web
        f = fit_font(ds, str(p.get("headline", "")), "serifb", W2 - 1.6 * PX, int(1.6 * PX))
        for j, ln in enumerate(wrap(ds, str(p.get("headline", "")), f, W2 - 1.6 * PX)[:3]):
            ds.text((0.8 * PX, y + j * f.size * 1.2), ln, font=f, fill=(20, 22, 28, 255), anchor="lt")
        y += 3 * f.size * 1.2 + 0.5 * PX
        for it in items[:n_show][:8]:
            for ln in wrap(ds, str(it.get("text", it) if isinstance(it, dict) else it), fb, W2 - 1.6 * PX)[:3]:
                ds.text((0.8 * PX, y), ln, font=fb, fill=(50, 54, 64, 255), anchor="lt")
                y += fb.size * 1.35
            y += 0.4 * PX
    # vệt sáng trên kính
    gl = np.zeros((H2, W2), np.float32)
    yy, xx = np.mgrid[0:H2, 0:W2]
    gl += np.clip(1 - np.abs((xx * 0.6 + yy) - H2 * 0.4) / (H2 * 0.35), 0, 1) * 18
    a = np.array(scr, np.float32)
    a[..., :3] = np.clip(a[..., :3] + gl[..., None], 0, 255)
    img.alpha_composite(Image.fromarray(a.astype(np.uint8), "RGBA"), (sx0, sy0))
    d.ellipse([wpx / 2 - 8, hpx - 0.8 * PX - 8, wpx / 2 + 8, hpx - 0.8 * PX + 8], fill=(60, 62, 70, 255))
    return img, w, h


def notebook(p, seed):
    """Sổ tay mở hai trang, gáy lò xo, chữ viết tay."""
    rng = rng_for(seed)
    w, h = 44, 29
    left = paper(w / 2, h, (240, 234, 214), rng, age=0.35)
    right = paper(w / 2, h, (242, 236, 216), rng, age=0.35)
    img = Image.new("RGBA", (int(w * PX), int(h * PX)), (0, 0, 0, 0))
    img.alpha_composite(left, (0, 0))
    img.alpha_composite(right, (int(w * PX / 2), 0))
    d = ImageDraw.Draw(img)
    for k in range(1, int(h / 0.9)):
        y = int((2.4 + k * 0.9) * PX)
        if y < h * PX - 20:
            d.line([(0.8 * PX, y), (w * PX / 2 - 1.2 * PX, y)], fill=(160, 180, 205, 200), width=2)
            d.line([(w * PX / 2 + 1.2 * PX, y), (w * PX - 0.8 * PX, y)], fill=(160, 180, 205, 200), width=2)
    # gáy và bóng giữa
    a = np.array(img, np.float32)
    xx = np.arange(a.shape[1], dtype=np.float32)
    sh = 1 - 0.35 * np.exp(-((xx - w * PX / 2) / (1.2 * PX)) ** 2)
    a[..., :3] *= sh[None, :, None]
    img = Image.fromarray(a.astype(np.uint8), "RGBA")
    d = ImageDraw.Draw(img)
    for k in range(int(h / 1.5)):
        y = (1.0 + k * 1.5) * PX
        d.ellipse([w * PX / 2 - 0.5 * PX, y, w * PX / 2 + 0.5 * PX, y + 0.7 * PX], outline=(80, 82, 90, 255),
                  width=5)
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dl = ImageDraw.Draw(lay)
    title = str(p.get("title", ""))
    ft = fit_font(dl, title, "hand", (w / 2 - 3) * PX, int(2.2 * PX))
    dl.text((w * PX / 4, 3.0 * PX), title, font=ft, fill=(150, 20, 25, 255), anchor="mm")
    if p.get("date"):
        dl.text((w * PX / 4, 6.0 * PX), str(p["date"]), font=font("hand", int(1.6 * PX)), fill=(20, 25, 70, 255),
                anchor="mm")
    lines = p.get("lines", [])
    f = font("hand", int(1.25 * PX))
    y = 3.3 * PX
    for ln in lines:
        for part in wrap(dl, str(ln), f, (w / 2 - 3) * PX):
            dl.text((w * PX / 2 + 1.6 * PX, y), part, font=f, fill=(20, 25, 70, 255), anchor="lm")
            y += 1.8 * PX
            if y > (h - 1.5) * PX:
                break
    img = ink(img, lay, 0.94, rng, 0.2)
    return img, w, h


def newspaper(p, seed):
    """Trang nhất tờ báo (tên báo hư cấu hoặc chữ thường, không logo thật)."""
    rng = rng_for(seed)
    w, h = 34, 44
    img = paper(w, h, (226, 222, 208), rng, age=0.5, grain=0.07)
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    name = str(p.get("name", "TIN TỨC"))
    fn = fit_font(d, name, "serifb", (w - 4) * PX, int(3.4 * PX))
    d.text((w * PX / 2, 2.8 * PX), name, font=fn, fill=(15, 15, 18, 255), anchor="mm")
    d.line([(1.5 * PX, 5.0 * PX), ((w - 1.5) * PX, 5.0 * PX)], fill=INK, width=5)
    d.text((1.5 * PX, 5.7 * PX), str(p.get("date", "")), font=font("serif", int(0.7 * PX)), fill=INK, anchor="lm")
    d.line([(1.5 * PX, 6.3 * PX), ((w - 1.5) * PX, 6.3 * PX)], fill=INK, width=2)
    hd = str(p.get("headline", ""))
    fh = font("serifb", int(2.4 * PX))
    lines = wrap(d, hd, fh, (w - 3) * PX)
    if len(lines) > 3:
        fh = font("serifb", int(1.8 * PX))
        lines = wrap(d, hd, fh, (w - 3) * PX)[:4]
    y = 8.0 * PX
    for ln in lines:
        d.text((1.5 * PX, y), ln, font=fh, fill=(12, 12, 14, 255), anchor="lm")
        y += fh.size * 1.15
    if p.get("sub"):
        fs = font("serif", int(1.0 * PX))
        for ln in wrap(d, str(p["sub"]), fs, (w - 3) * PX)[:2]:
            d.text((1.5 * PX, y + 0.2 * PX), ln, font=fs, fill=(40, 40, 46, 255), anchor="lm")
            y += fs.size * 1.3
    y += 0.6 * PX
    ph = picture(p, int(18 * PX), int(13 * PX), rng)
    lay.paste(ph.convert("RGBA"), (int(1.5 * PX), int(y)))
    for col in range(2):
        x0 = (20.5 + col * 6.4) * PX if col == 0 else (27.0) * PX
        x0 = (20.3 + col * 6.6) * PX
        yy = y
        while yy < (h - 1.5) * PX:
            L = rng.uniform(0.7, 1.0) * 5.6 * PX
            d.rectangle([x0, yy - 0.09 * PX, x0 + L, yy + 0.09 * PX], fill=(70, 70, 76, 170))
            yy += 0.58 * PX
    yy = y + 14 * PX
    while yy < (h - 1.5) * PX:
        L = rng.uniform(0.7, 1.0) * 17 * PX
        d.rectangle([1.5 * PX, yy - 0.09 * PX, 1.5 * PX + L, yy + 0.09 * PX], fill=(70, 70, 76, 170))
        yy += 0.58 * PX
    img = ink(img, lay, 0.9, rng, 0.25)
    return img, w, h


def photo(p, seed):
    """Ảnh của anh (hoặc ảnh minh hoạ) in trên giấy ảnh viền trắng, có chú thích và nguồn ảnh."""
    rng = rng_for(seed)
    iw, ih = (24, 16) if not p.get("portrait") else (16, 22)
    w, h = iw + 1.6, ih + 3.6
    img = paper(w, h, (240, 238, 232), rng, age=0.25)
    img.paste(picture(p, int(iw * PX), int(ih * PX), rng), (int(0.8 * PX), int(0.8 * PX)))
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    if p.get("caption"):
        f = fit_font(d, p["caption"], "hand", (w - 2) * PX, int(1.1 * PX))
        d.text((w * PX / 2, (ih + 1.9) * PX), p["caption"], font=f, fill=(25, 30, 60, 255), anchor="mm")
    if p.get("credit"):
        f = fit_font(d, "Ảnh: " + p["credit"], "sans", (w - 2) * PX, int(0.6 * PX))
        d.text(((w - 0.8) * PX, (h - 0.55) * PX), "Ảnh: " + p["credit"], font=f, fill=(70, 70, 76, 255), anchor="rm")
    img = ink(img, lay, 0.94, rng, 0.15)
    return img, w, h


def titlecard(p, seed):
    """Thẻ chữ lớn (mốc thời gian, con số): giấy đen chữ trắng đỏ."""
    rng = rng_for(seed)
    w, h = 30, 17
    img = paper(w, h, (30, 28, 30), rng, age=0.3)
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    t = str(p.get("text", ""))
    f = fit_font(d, t, "sansb", (w - 3) * PX, int(5.5 * PX))
    d.text((w * PX / 2, h * PX * (0.45 if p.get("sub") else 0.5)), t, font=f, fill=(240, 236, 226, 255),
           anchor="mm")
    if p.get("sub"):
        fs = fit_font(d, str(p["sub"]), "sans", (w - 3) * PX, int(1.4 * PX))
        d.text((w * PX / 2, h * PX * 0.78), str(p["sub"]), font=fs, fill=(214, 60, 60, 255), anchor="mm")
    img = ink(img, lay, 0.96, rng, 0.1)
    return img, w, h


# ---------- tấm nền riêng cho từng kiểu dựng (đặt dưới nhóm đạo cụ) ----------

def backdrop(style, seed, w, h):
    rng = rng_for(seed)
    if style == "board":
        return cork(w, h, rng), w, h
    if style == "screen":
        wpx, hpx = int(w * PX), int(h * PX)
        n = noise(hpx, wpx, 6, rng)
        base = np.array([34, 36, 40], np.float32)[None, None] * (0.85 + 0.3 * n[..., None])
        img = Image.fromarray(np.dstack([base.clip(0, 255), np.full((hpx, wpx), 255)]).astype(np.uint8), "RGBA")
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([0, 0, wpx - 1, hpx - 1], radius=int(1.2 * PX), outline=(18, 18, 20, 255), width=6)
        return img, w, h
    if style == "newsroom":
        img = paper(w, h, (176, 178, 172), rng, age=0.5, grain=0.06)
        return img, w, h
    if style == "notebook":
        wpx, hpx = int(w * PX), int(h * PX)
        n = noise(hpx, wpx, 4, rng) * 0.5 + noise(hpx, wpx, 40, rng) * 0.5
        base = np.array([86, 46, 32], np.float32)[None, None] * (0.75 + 0.4 * n[..., None])
        img = Image.fromarray(np.dstack([base.clip(0, 255), np.full((hpx, wpx), 255)]).astype(np.uint8), "RGBA")
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([int(0.6 * PX), int(0.6 * PX), wpx - int(0.6 * PX), hpx - int(0.6 * PX)],
                            radius=int(1.0 * PX), outline=(200, 170, 120, 160), width=3)
        return img, w, h
    return None


BUILDERS = {
    "polaroid": polaroid, "note": note, "typewriter": typewriter, "folder": folder, "calendar": calendar,
    "document": document, "verdict": verdict, "envelope": envelope, "stamps": stamps, "clipping": clipping,
    "board": board, "chart": chart, "table": table, "causemap": causemap, "map": map_, "timeline": timeline,
    "compare": compare, "screen": screen, "notebook": notebook, "newspaper": newspaper, "photo": photo,
    "titlecard": titlecard,
}
DYNAMIC = {"typewriter", "chart", "map", "timeline", "screen", "table"}
EMISSIVE = {"screen"}


def build(p, seed, **kw):
    fn = BUILDERS.get(p.get("type"), note)
    return fn(p, seed, **kw)


def table_texture(w_cm, h_cm, px_per_cm, seed="table"):
    """Mat ban go toi, van go chay doc truc x."""
    rng = rng_for(seed)
    w, h = int(w_cm * px_per_cm), int(h_cm * px_per_cm)
    plank = 22 * px_per_cm
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    n1 = noise(h, w, int(3 * px_per_cm), rng)
    n2 = noise(h // 4 + 1, w // 4 + 1, 4, rng)
    n2 = np.array(Image.fromarray((n2 * 255).astype(np.uint8)).resize((w, h), Image.BILINEAR), np.float32) / 255
    grain = np.sin((yy + n1 * 2.5 * px_per_cm + xx * 0.01) / (0.22 * px_per_cm) + n2 * 1.5) * 0.5 + 0.5
    idx = (yy // plank).astype(int)
    tone = rng.uniform(0.8, 1.15, idx.max() + 2)[idx]
    base = np.array([88, 60, 40], np.float32)
    rgb = base[None, None] * (tone * (0.72 + 0.28 * grain) * (0.85 + 0.3 * n1))[..., None]
    seam = (yy % plank) < max(1, 0.12 * px_per_cm)
    rgb[seam] *= 0.45
    # vet coc ca phe
    for _ in range(5):
        cx, cy, r = rng.random() * w, rng.random() * h, (3.5 + rng.random()) * px_per_cm
        d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
        ring = np.exp(-((d - r) / (0.25 * px_per_cm)) ** 2) * 0.25 + (d < r) * 0.06
        rgb *= (1 - ring)[..., None]
    return rgb.clip(0, 255).astype(np.uint8)
