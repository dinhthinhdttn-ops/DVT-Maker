"""Bộ đồ nghề theo mẫu giao diện: nền động, khung ảnh, bảng nền, tiêu đề phần, dải tên, mục số, mục danh sách.
Phần tĩnh vẽ một lần rồi giữ trong bộ nhớ (theo cỡ), mỗi khung hình chỉ dán và làm hiệu ứng."""
from __future__ import annotations

from collections import OrderedDict

import cv2
import numpy as np
from PIL import Image, ImageDraw

from . import draw as D
from .themes import color as tcolor


class LRU(OrderedDict):
    def __init__(self, n):
        super().__init__()
        self.n = n

    def get_or(self, key, fn):
        if key in self:
            self.move_to_end(key)
            return self[key]
        v = fn()
        self[key] = v
        while len(self) > self.n:
            self.popitem(last=False)
        return v


class Kit:
    def __init__(self, theme: dict, W: int, H: int):
        self.t = theme
        self.W, self.H = W, H
        self.portrait = H > W
        self.u = (W / 1080) if self.portrait else (W / 1920)     # đơn vị: 1 điểm thiết kế
        self.c = LRU(160)
        self.dark = bool(theme.get("dark", True))
        self.head_family = (theme.get("font") or {}).get("head", "montserrat")
        self.body_family = (theme.get("font") or {}).get("body", "montserrat")

    # ------------------------------------------------------------ tiện ích
    def px(self, v) -> int:
        return int(round(v * self.u))

    def col(self, v, default="#ffffff"):
        return D.hexrgb(tcolor(self.t, v, default))

    def fill(self, h, w, spec, c1=None, c2=None):
        """Tô nền: 'metal' (ánh kim), màu, hoặc chuyển màu c1→c2."""
        if spec == "metal":
            return D.metal(h, w, self.t.get("metal") or [[0, self.t["accent"]], [1, self.t["accent2"]]])
        if spec in ("accent", "accent2"):
            return np.broadcast_to(np.array(self.col(spec), np.float32), (h, w, 3)).copy()
        if spec:
            return np.broadcast_to(np.array(D.hexrgb(spec), np.float32), (h, w, 3)).copy()
        return D.linear(h, w, c1 or "#222222", c2 or c1 or "#111111")

    # ------------------------------------------------------------ nền
    def background_base(self):
        """Nền lớn hơn khung 8% để trôi nhẹ."""
        def make():
            W, H = int(self.W * 1.08), int(self.H * 1.08)
            b = self.t["bg"]
            kind = b.get("kind", "gradient")
            if kind == "radial":
                yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
                r = np.sqrt(((xx - W * 0.5) / (W * 0.62)) ** 2 + ((yy - H * 0.42) / (H * 0.75)) ** 2)
                r = np.clip(r, 0, 1)[..., None]
                c1, c2 = np.array(D.hexrgb(b["c1"]), np.float32), np.array(D.hexrgb(b["c2"]), np.float32)
                img = c1 * (1 - r) + c2 * r
            elif kind == "paper":
                img = D.linear(H, W, b["c1"], b["c2"])
                rng = np.random.default_rng(5)
                n = cv2.GaussianBlur(rng.normal(0, 1, (H, W)).astype(np.float32), (0, 0), 1.6) * 6
                n += cv2.resize(rng.normal(0, 1, (12, 20)).astype(np.float32), (W, H),
                                interpolation=cv2.INTER_CUBIC) * 4
                img = img + n[..., None]
            else:
                img = D.linear(H, W, b["c1"], b["c2"])
            img = self._motif(img, b, W, H)
            v = float(b.get("vignette", 0.3))
            if v:
                yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
                r2 = ((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2
                img = img * (1 - v * np.clip(r2 / 2, 0, 1) ** 1.3)[..., None]
            return np.clip(img, 0, 255).astype(np.uint8)
        return self.c.get_or(("bg",), make)

    def _motif(self, img, b, W, H):
        m = b.get("motif", "none")
        if m == "none":
            return img
        a = float(b.get("motif_alpha", 0.15))
        mc = np.array(D.hexrgb(b.get("motif_color", "#ffffff")), np.float32)
        lay = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(lay)
        u = W / (1920 * 1.08) if W > H else W / (1080 * 1.08)
        if m == "sen":          # hoa sen cách điệu ở hai góc dưới, vẽ mới bằng đường cong
            for cx, cy, s in ((W * 0.08, H * 0.98, 1.0), (W * 0.92, H * 0.98, 1.0), (W * 0.5, H * 1.08, 0.7)):
                R = 300 * u * s
                for k in range(-3, 4):
                    ang = np.deg2rad(90 + k * 22)
                    px, py = cx + np.cos(ang) * R * 0.55, cy - np.sin(ang) * R * 0.55
                    bb = [px - R * 0.22, py - R * 0.55, px + R * 0.22, py + R * 0.55]
                    pet = Image.new("L", (W, H), 0)
                    ImageDraw.Draw(pet).ellipse(bb, outline=255, width=max(2, int(4 * u)))
                    pet = pet.rotate(-k * 22, center=(px, py))
                    lay = Image.fromarray(np.maximum(np.asarray(lay), np.asarray(pet)))
            d = ImageDraw.Draw(lay)
            for r in range(6):          # vòng tròn đồng tâm mờ ở giữa
                rr = (220 + r * 90) * u
                d.ellipse([W / 2 - rr, H * 0.45 - rr, W / 2 + rr, H * 0.45 + rr], outline=90, width=max(1, int(2 * u)))
        elif m == "doi":        # đồi chè, ruộng bậc thang: các đường sóng ở nửa dưới
            for k in range(12):
                y0 = H * (0.55 + k * 0.045)
                pts = [(x, y0 + 30 * u * np.sin(x / (W / 3.2) + k * 0.7)) for x in np.linspace(0, W, 80)]
                d.line(pts, fill=200 - k * 8, width=max(2, int(5 * u)))
        elif m == "luoi":
            step = int(80 * u) or 8
            for x in range(0, W, step):
                d.line([(x, 0), (x, H)], fill=110, width=1)
            for y in range(0, H, step):
                d.line([(0, y), (W, y)], fill=110, width=1)
        elif m == "vo":         # trang vở: dòng kẻ ngang và lề đỏ
            step = int(54 * u) or 8
            for y in range(int(140 * u), H, step):
                d.line([(0, y), (W, y)], fill=200, width=max(1, int(2 * u)))
        elif m == "goc":        # khối góc tối giản
            d.polygon([(W, 0), (W, H * 0.45), (W * 0.72, 0)], fill=255)
            d.polygon([(0, H), (W * 0.22, H), (0, H * 0.7)], fill=200)
        elif m == "nen":        # đốm sáng ấm như ánh nến
            r = np.random.default_rng(9)
            for _ in range(26):
                x, y, rr = r.uniform(0, W), r.uniform(H * 0.3, H), r.uniform(20, 90) * u
                d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=int(r.uniform(80, 200)))
            lay = Image.fromarray(cv2.GaussianBlur(np.asarray(lay), (0, 0), 18 * u + 1))
        k = (np.asarray(lay, np.float32) / 255 * a)[..., None]
        if m == "vo":
            margin = np.zeros((H, W), np.float32)
            x = int(170 * u)
            margin[:, x:x + max(2, int(3 * u))] = 1
            img = img * (1 - margin[..., None] * 0.5) + np.array([224, 90, 90], np.float32) * margin[..., None] * 0.5
        return img * (1 - k) + mc * k

    def background(self, t):
        base = self.background_base()
        drift = float(self.t["bg"].get("drift", 1.0))
        z = 1.0 + 0.012 * np.sin(t * 0.16) * drift
        dx = 10 * self.u * np.sin(t * 0.11) * drift
        H1, W1 = base.shape[:2]
        s = z * self.W / (W1 / 1.04)
        M = np.float32([[s, 0, self.W / 2 - W1 / 2 * s + dx], [0, s, self.H / 2 - H1 / 2 * s]])
        o = cv2.warpAffine(base, M, (self.W, self.H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        p = self.t.get("particles") or {}
        if p.get("on"):
            D.dust(o, t, float(p.get("k", 0.7)), D.hexrgb(p.get("color", "#ffdc82")), int(p.get("n", 50)))
        return o

    # ------------------------------------------------------------ khung ảnh
    def frame_layer(self, w, h):
        """Khung quanh vùng ảnh w×h. Trả (rgb, alpha, lề) với vùng ảnh ở [lề:lề+h, lề:lề+w] để trống."""
        def make():
            f = self.t.get("frame") or {}
            st = f.get("style", "thin")
            v = self.px(f.get("width", 12)) if st != "none" else 0
            pad = self.px(40)
            P = pad + v
            Wt, Ht = w + 2 * P, h + 2 * P
            al = np.zeros((Ht, Wt), np.float32)
            rgb = np.zeros((Ht, Wt, 3), np.float32)
            r = self.px(5 if st == "gold" else (16 if st == "round" else 2))
            if st == "gold":
                outer = D.rounded_mask(w + 2 * v, h + 2 * v, r)
                al[pad:pad + h + 2 * v, pad:pad + w + 2 * v] = outer
                rgb[pad:pad + h + 2 * v, pad:pad + w + 2 * v] = self.fill(h + 2 * v, w + 2 * v, "metal")
                inner = max(2, self.px(6))
                hi = inner // 2
                rgb[P - inner:P + h + inner, P - inner:P + w + inner] = (110, 14, 10)
                rgb[P - hi:P + h + hi, P - hi:P + w + hi] = self.fill(h + 2 * hi, w + 2 * hi, "metal")[::-1]
                for cx, cy in ((pad + v / 2, pad + v / 2), (pad + w + 1.5 * v, pad + v / 2),
                               (pad + v / 2, pad + h + 1.5 * v), (pad + w + 1.5 * v, pad + h + 1.5 * v)):
                    rr = v * 0.95
                    m = Image.new("L", (Wt, Ht), 0)
                    ImageDraw.Draw(m).polygon([(cx, cy - rr), (cx + rr, cy), (cx, cy + rr), (cx - rr, cy)], fill=255)
                    mm = np.asarray(m, np.float32)[..., None] / 255
                    rgb = rgb * (1 - mm) + np.array([255, 236, 170], np.float32) * mm
                    al = np.maximum(al, mm[..., 0])
                    m2 = Image.new("L", (Wt, Ht), 0)
                    ImageDraw.Draw(m2).ellipse([cx - rr * 0.36, cy - rr * 0.36, cx + rr * 0.36, cy + rr * 0.36],
                                               fill=255)
                    mm = np.asarray(m2, np.float32)[..., None] / 255
                    rgb = rgb * (1 - mm) + np.array([184, 12, 16], np.float32) * mm
            elif st in ("thin", "round", "paper"):
                c = np.array(D.hexrgb(f.get("color", "#ffffff")), np.float32)
                if st == "paper":
                    v = max(v, self.px(14))
                    P = pad + v
                outer = D.rounded_mask(w + 2 * v, h + 2 * v, r + v) if v else np.ones((h, w), np.float32)
                al[pad:pad + h + 2 * v, pad:pad + w + 2 * v] = outer
                rgb[pad:pad + h + 2 * v, pad:pad + w + 2 * v] = c
            al[P:P + h, P:P + w] = 1.0 if st != "round" else D.rounded_mask(w, h, r)
            sh = D.drop_shadow((al > 0.5).astype(np.float32), self.px(14), 0.55 if self.dark else 0.3,
                               self.px(7), self.px(13))
            A = al + sh * (1 - al)
            rgb = rgb * (al / np.maximum(A, 1e-4))[..., None]
            return np.clip(rgb, 0, 255).astype(np.uint8), A.astype(np.float32), P
        return self.c.get_or(("frame", w, h), make)

    def framed(self, o, img, x, y, k=1.0, sc=1.0):
        """Dán ảnh img (h×w) có khung lên o, góc trên trái vùng ảnh tại (x, y)."""
        h, w = img.shape[:2]
        rgb, al, P = self.frame_layer(w, h)
        if k >= 0.999 and abs(sc - 1) < 1e-3:
            X, Y = int(x) - P, int(y) - P
            Ht, Wt = al.shape
            for r0, r1, c0, c1 in ((0, P, 0, Wt), (Ht - P, Ht, 0, Wt), (P, Ht - P, 0, P), (P, Ht - P, Wt - P, Wt)):
                D.put(o, rgb[r0:r1, c0:c1], al[r0:r1, c0:c1], X + c0, Y + r0)
            st = (self.t.get("frame") or {}).get("style")
            if st == "round":
                m = al[P:P + h, P:P + w]
                D.put(o, img, m, int(x), int(y))
            else:
                x0, y0 = max(0, int(x)), max(0, int(y))
                x1, y1 = min(self.W, int(x) + w), min(self.H, int(y) + h)
                if x1 > x0 and y1 > y0:
                    o[y0:y1, x0:x1] = img[y0 - int(y):y1 - int(y), x0 - int(x):x1 - int(x)]
            return
        full = rgb.copy()
        full[P:P + h, P:P + w] = img
        D.put(o, full, al, x - P, y - P, k, sc)

    # ------------------------------------------------------------ bảng nền
    def panel_layer(self, w, h, title=""):
        def make():
            pn = self.t["panel"]
            p = self.px(30)
            Wt, Ht = w + 2 * p, h + 2 * p
            al = np.zeros((Ht, Wt), np.float32)
            rgb = np.zeros((Ht, Wt, 3), np.float32)
            r = self.px(pn.get("radius", 14))
            m = D.rounded_mask(w, h, r)
            al[p:p + h, p:p + w] = m * float(pn.get("alpha", 0.92))
            rgb[p:p + h, p:p + w] = D.linear(h, w, pn["c1"], pn["c2"])
            bw = self.px(pn.get("border_w", 3))
            if pn.get("border") and bw:
                ring = D.rounded_mask(w, h, r) - np.pad(D.rounded_mask(w - 2 * bw, h - 2 * bw, max(0, r - bw)),
                                                         bw)
                ring = np.clip(ring, 0, 1)
                bc = self.fill(h, w, pn["border"])
                rgb[p:p + h, p:p + w] = rgb[p:p + h, p:p + w] * (1 - ring[..., None]) + bc * ring[..., None]
                al[p:p + h, p:p + w] = np.maximum(al[p:p + h, p:p + w], ring)
            if pn.get("inner") and w > 40 and h > 40:
                g = self.px(10)
                ring2 = np.zeros((h, w), np.float32)
                im = Image.new("L", (w, h), 0)
                ImageDraw.Draw(im).rounded_rectangle((g, g, w - g - 1, h - g - 1), radius=max(0, r - g // 2),
                                                     outline=255, width=max(1, self.px(1.4)))
                ring2 = np.asarray(im, np.float32) / 255 * 0.45
                ac = np.array(self.col("accent"), np.float32)
                rgb[p:p + h, p:p + w] = rgb[p:p + h, p:p + w] * (1 - ring2[..., None]) + ac * ring2[..., None]
            if pn.get("sketch"):         # nét vẽ tay hơi lệch
                im = Image.new("L", (Wt, Ht), 0)
                ImageDraw.Draw(im).rounded_rectangle((p + self.px(6), p + self.px(5), p + w - self.px(3),
                                                      p + h - self.px(2)), radius=r, outline=255,
                                                     width=max(1, self.px(2)))
                sk = np.asarray(im, np.float32) / 255 * 0.5
                rgb = rgb * (1 - sk[..., None]) + np.array(D.hexrgb(pn.get("border") or "#2b2b2b")) * sk[..., None]
                al = np.maximum(al, sk)
            sh = D.drop_shadow((al > 0.3).astype(np.float32), self.px(10), float(pn.get("shadow", 0.45)),
                               self.px(4), self.px(8))
            if title:
                tw = int(D.text_w(title, self.px(31), "ExtraBold", self.head_family)) + self.px(68)
                th = self.px(58)
                tx, ty = p + w // 2 - tw // 2, p - self.px(27)
                pm = D.rounded_mask(tw, th, th // 2)
                tb = self.fill(th, tw, pn.get("title_bg", "accent"))
                sl = (slice(max(0, ty), ty + th), slice(tx, tx + tw))
                rgb[sl] = rgb[sl] * (1 - pm[..., None]) + tb * pm[..., None]
                al[sl] = np.maximum(al[sl], pm)
            A = al + sh * (1 - al)
            rgb = rgb * (al / np.maximum(A, 1e-4))[..., None]
            out = np.clip(rgb, 0, 255).astype(np.uint8)
            if title:
                D.put_text(out, title, p + w // 2, p + self.px(2), self.px(31),
                           tcolor(self.t, pn.get("title_fg", "#1b1b1b")), "ExtraBold", self.head_family, "mm")
            return out, A.astype(np.float32), p
        return self.c.get_or(("panel", w, h, title), make)

    def panel(self, o, x, y, w, h, t, ta, title=""):
        """Bảng nền hiện từ trên xuống lúc ta. Trả độ hiện (0..1)."""
        u = D.eo((t - ta) / 0.7)
        if u <= 0:
            return 0.0
        rgb, al, p = self.panel_layer(w, h, title)
        if u < 1:
            hh = al.shape[0]
            m = np.clip((hh * u - np.arange(hh)) / max(1, self.px(18)), 0, 1)[:, None]
            al = (al * m).astype(np.float32)
        D.put(o, rgb, al, x - p, y - p, D.cl(u * 1.6))
        return u

    def highlight(self, o, x, y, w, h, k):
        if k <= 0:
            return
        c = np.array(D.hexrgb(self.t["panel"].get("highlight", "#ffb44a")), np.float32)
        x0, y0, x1, y1 = max(0, int(x)), max(0, int(y)), min(self.W, int(x + w)), min(self.H, int(y + h))
        if x1 <= x0 or y1 <= y0:
            return
        b = o[y0:y1, x0:x1].astype(np.float32)
        if self.dark:
            o[y0:y1, x0:x1] = np.clip(b + c * 0.45 * k * 0.6, 0, 255).astype(np.uint8)
        else:
            o[y0:y1, x0:x1] = (b * (1 - 0.7 * k) + c * 0.7 * k).astype(np.uint8)

    # ------------------------------------------------------------ chữ số và nhãn
    def number_style(self):
        n = self.t.get("number") or {}
        if n.get("grad"):
            return {"grad": tuple(n["grad"])}
        return {"color": tcolor(self.t, n.get("color", "accent"))}

    def num_text(self, o, s, x, y, size, anchor="mm", k=1.0, sc=1.0):
        st = self.number_style()
        sh = 0.55 if self.dark else 0.0
        D.put_text(o, s, x, y, size, st.get("color", "#ffffff"), "ExtraBold", self.head_family, anchor, k,
                   grad=st.get("grad"), shadow=sh, sc=sc)

    def label_text(self, o, s, x, y, size, anchor="mm", k=1.0, weight="SemiBold", color=None):
        D.put_text(o, s, x, y, size, color or tcolor(self.t, "label"), weight, self.body_family, anchor, k,
                   shadow=0.35 if self.dark else 0.0)

    # ------------------------------------------------------------ tiêu đề phần (góc trên)
    def title_chip(self, o, part_label, title, t, ta, over_photo=False):
        if not title:
            return
        u = D.eo((t - ta) / 0.6)
        if u <= 0:
            return
        ts = self.t.get("title") or {}
        fam = ts.get("family") or self.head_family
        size = self.px(43 if not self.portrait else 46)
        x0 = self.px(60) - self.px(60) * (1 - u)
        y = self.px(74)
        k = D.cl(u * 1.6)
        lab = part_label
        if lab and ts.get("style") != "plain":
            pw = int(D.text_w(lab, self.px(29), "ExtraBold", fam)) + self.px(46)
            ph = self.px(56)
            pm = D.rounded_mask(pw, ph, ph // 2 if ts.get("style") == "pill" else self.px(4))
            rgb = self.fill(ph, pw, ts.get("bg", "accent")).astype(np.uint8)
            D.put(o, rgb, pm, x0, y - ph // 2, k)
            D.put_text(o, lab, x0 + pw / 2, y, self.px(29), tcolor(self.t, ts.get("fg", "#1b1b1b")), "ExtraBold",
                       fam, "mm", k)
            x0 += pw + self.px(26)
        if self.portrait:
            lines = D.wrap(title, self.W - x0 - self.px(50), size, "ExtraBold", fam, 2)
        else:
            lines = [title]
        for j, ln in enumerate(lines):
            D.put_text(o, ln, x0, y + j * size * 1.15, size, tcolor(self.t, ts.get("text", "text")), "ExtraBold", fam,
                       "lm", k, shadow=float(ts.get("shadow", 0.6)) + (0.3 if over_photo else 0.0))

    # ------------------------------------------------------------ dải tên dưới ảnh
    def ribbon_layer(self, s):
        def make():
            rb = self.t.get("ribbon") or {}
            fam = self.head_family
            cs = self.px(37)
            maxw = (self.W - self.px(160)) if not self.portrait else (self.W - self.px(90))
            lines = D.wrap(s, maxw - self.px(190), cs, "ExtraBold", fam, 2)
            while max(D.text_w(x, cs, "ExtraBold", fam) for x in lines) > maxw - self.px(190) and cs > 14:
                cs -= 2
            w = int(max(D.text_w(x, cs, "ExtraBold", fam) for x in lines)) + self.px(190)
            h = self.px(92) + (len(lines) - 1) * int(cs * 1.2)
            m = Image.new("L", (w, h), 0)
            dd = ImageDraw.Draw(m)
            hexs = rb.get("style", "hex") == "hex"
            cut = self.px(28) if hexs else 0
            dd.polygon([(cut, 0), (w - cut, 0), (w, h / 2), (w - cut, h), (cut, h), (0, h / 2)], fill=255)
            al = np.asarray(m, np.float32) / 255
            rgb = D.linear(h, w, rb.get("c1", "#c4141a"), rb.get("c2", "#680006"))
            if hexs:
                ring = Image.new("L", (w, h), 0)
                ImageDraw.Draw(ring).polygon([(cut, 0), (w - cut, 0), (w, h / 2), (w - cut, h), (cut, h), (0, h / 2)],
                                             outline=255, width=max(2, self.px(5)))
                rr = np.asarray(ring, np.float32)[..., None] / 255
                rgb = rgb * (1 - rr) + self.fill(h, w, "metal") * rr
            rgb, A = D.with_shadow(rgb, al, self.px(18), self.px(9), 0.5, 0, self.px(8))
            out = rgb.copy()
            fg = tcolor(self.t, rb.get("fg", "accent"))
            grad = tuple(self.t["number"]["grad"]) if rb.get("fg", "accent") == "accent" and \
                self.t.get("number", {}).get("grad") else None
            for j, ln in enumerate(lines):
                yy = self.px(18) + h / 2 + (j - (len(lines) - 1) / 2) * cs * 1.2
                D.put_text(out, ln, self.px(18) + w / 2, yy, cs, fg, "ExtraBold", fam, "mm", grad=grad)
            return out, A
        return self.c.get_or(("ribbon", s), make)

    def ribbon(self, o, s, t, ta, cy):
        if not s:
            return
        u = D.eo((t - ta) / 0.75)
        if u <= 0:
            return
        im, al = self.ribbon_layer(s)
        h, w = al.shape
        if u < 1:
            m = np.clip((w / 2 * u - np.abs(np.arange(w) - w / 2)) / max(1, self.px(14)), 0, 1)[None]
            al = (al * m).astype(np.float32)
        X, Y = int(self.W / 2 - w / 2), int(cy - h / 2)
        D.put(o, im, al, X, Y)
        q = (t - ta - 0.8) / 1.1
        if 0 < q < 1 and self.dark:
            g = (np.exp(-((np.arange(w) - (-150 + (w + 300) * q)) / 60.0) ** 2)[None] * al * 0.45)[..., None]
            x0, y0 = max(0, X), max(0, Y)
            x1, y1 = min(self.W, X + w), min(self.H, Y + h)
            if x1 > x0 and y1 > y0:
                d = o[y0:y1, x0:x1]
                d[:] = np.clip(d + g[y0 - Y:y1 - Y, x0 - X:x1 - X] * np.array([255, 225, 140]), 0, 255).astype(np.uint8)
