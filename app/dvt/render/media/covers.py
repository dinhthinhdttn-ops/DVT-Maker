"""Bìa mở đầu, bìa từng phần và màn kết. Ba cách làm, dùng chung một kiểu chuyển động:
logo hiện trước, chữ bay hoặc trồi lên theo từng từ đúng lúc giọng đọc tới, hình trang trí trượt vào từ hai bên.

cover["mode"]:
  "mau"  mẫu bìa có sẵn của mẫu giao diện: anh nhập chữ và logo
  "nen"  ảnh nền của anh (chưa có chữ): chữ và logo đặt theo vị trí, cỡ, màu, kiểu chữ anh chọn
  "boc"  bìa hoàn chỉnh đã bóc lớp: nền đã vá + từng lớp chữ, logo, trang trí. Bóc không đạt (ok = false) thì
         giữ nguyên bìa gốc, chỉ thêm hiệu ứng nhẹ (phóng chậm, ánh sáng, bụi sáng)
"""
from __future__ import annotations

import os
import re
import unicodedata

import cv2
import numpy as np
from PIL import Image

from . import draw as D


def _toks(s):
    s = unicodedata.normalize("NFC", (s or "").lower())
    return [w for w in re.findall(r"[0-9a-zà-ỹđ]+", s)]


def word_times(lines_words, sents, t0, t1):
    """Thời điểm hiện từng từ: tìm từ trong lời đọc của cảnh; không thấy thì rải đều trong cảnh.
    lines_words: [[từ, ...], ...]; sents: [{"text", "start", "end"}]."""
    stream = []
    for s in sents:
        tk = _toks(s.get("text", ""))
        for k, w in enumerate(tk):
            stream.append((w, s["start"] + (s["end"] - s["start"]) * k / max(1, len(tk))))
    flat = [w for ln in lines_words for w in ln]
    n = max(1, len(flat))
    span_a, span_b = t0 + 0.9, max(t0 + 1.5, t1 - 0.9)
    out, ptr, idx = [], 0, 0
    for ln in lines_words:
        row = []
        for w in ln:
            tk = _toks(w)
            got = None
            if tk:
                for j in range(ptr, min(len(stream), ptr + 40)):
                    if stream[j][0] == tk[0]:
                        got = stream[j][1]
                        ptr = j + 1
                        break
            if got is None:
                got = span_a + (span_b - span_a) * idx / n
            row.append(got)
            idx += 1
        out.append(row)
    # không để từ sau hiện trước từ trước
    last = t0 + 0.6
    for row in out:
        for k in range(len(row)):
            row[k] = max(row[k], last + 0.06)
            last = row[k]
    return out


class Cover:
    """Một bìa đã chuẩn bị: nền, lớp logo, các từ (lớp + vị trí + thời điểm), hình trang trí."""

    def __init__(self, r, sc, a, b, sents):
        self.r, self.kit, self.sc, self.a, self.b = r, r.kit, sc, a, b
        cv = dict(sc.get("cover") or {})
        self.cv = cv
        self.mode = cv.get("mode") or "mau"
        k = self.kit
        W, H = k.W, k.H
        self.logo = None
        self.words = []          # [(rgb, alpha, x, y, t, kieu, dong)]
        self.decos = []          # [(rgb, alpha, x, y, side)]
        self.bg = None
        self.fallback = False
        if self.mode == "boc" and cv.get("ok") and cv.get("clean_bg") and os.path.exists(cv["clean_bg"]):
            self._prep_boc(cv, sents)
        elif self.mode == "boc":
            self.fallback = True
            self.bg = self._img(cv.get("orig") or cv.get("bg"), W, H, 1.09)
        else:
            if self.mode == "nen" and cv.get("bg") and os.path.exists(cv["bg"]):
                self.bg = self._img(cv["bg"], W, H, 1.09)
            self._prep_text(cv, sents)
            if self.mode == "mau":
                self._prep_deco()

    # ------------------------------------------------------------ chuẩn bị
    def _img(self, path, W, H, zoom):
        try:
            a = D.load_rgb(path)
        except Exception:  # noqa: BLE001
            return None
        return D.cover_crop(a, int(W * zoom), int(H * zoom), (0.5, 0.5))

    def _logo_layer(self, path, hpx):
        try:
            im = Image.open(path).convert("RGBA")
        except Exception:  # noqa: BLE001
            return None
        s = hpx / im.height
        im = im.resize((max(1, int(im.width * s)), max(1, int(hpx))), Image.LANCZOS)
        a = np.asarray(im)
        return a[..., :3].copy(), (a[..., 3].astype(np.float32) / 255)

    def _prep_text(self, cv, sents):
        k = self.kit
        W, H = k.W, k.H
        logo = cv.get("logo") or (self.r.brand.get("logo") if cv.get("use_brand_logo", True) else "")
        lines = [ln for ln in (cv.get("lines") or []) if (ln.get("text") or "").strip()]
        if not lines and self.sc.get("title"):
            lines = [{"text": self.sc["title"], "role": "title"}]
        if self.mode == "mau":          # vị trí theo mẫu: logo trên, nhãn phần, các dòng chữ ở giữa
            lh = int(H * (0.2 if not k.portrait else 0.12))
            if logo and os.path.exists(logo):
                L = self._logo_layer(logo, lh)
                if L:
                    self.logo = (L[0], L[1], W / 2 - L[1].shape[1] / 2, H * (0.12 if not k.portrait else 0.16))
            y = H * (0.44 if not k.portrait else 0.38) if self.logo else H * 0.34
            kick = cv.get("kicker") if "kicker" in cv else (self.sc.get("part_label", "") if
                                                             self.sc.get("layout") == "bia" else "")
            placed = []
            if kick:
                placed.append({"text": kick, "size": 0.05, "role": "kicker", "y": y})
                y += H * 0.1
            for ln in lines:
                role = ln.get("role", "title" if not placed or placed[-1]["role"] == "kicker" else "sub")
                size = float(ln.get("size") or (0.085 if role == "title" else 0.05))
                if k.portrait:
                    size *= 0.7
                maxw = W * 0.86
                fam = k.head_family
                px = int(H * size)
                for part in D.wrap(ln["text"], maxw, px, "ExtraBold", fam, 3):
                    placed.append({"text": part, "size": size, "role": role, "y": y + px * 0.55})
                    y += px * 1.25
                y += H * 0.02
            # canh giữa theo chiều dọc phần chữ
            if placed:
                top, bot = placed[0]["y"] - H * 0.04, placed[-1]["y"] + H * 0.04
                want = (H * (0.62 if self.logo else 0.5)) if not k.portrait else H * 0.55
                dy = want - (top + bot) / 2
                if self.logo:
                    dy = max(dy, (self.logo[3] + self.logo[1].shape[0] + H * 0.06) - top)
                for p in placed:
                    p["y"] += dy
            lines_spec = [dict(p, x=0.5, anchor="mm") for p in placed]
        else:                         # ảnh nền của anh: vị trí, cỡ, màu, kiểu chữ theo từng dòng
            lines_spec = []
            for ln in lines:
                lines_spec.append({"text": ln["text"], "size": float(ln.get("size") or 0.07), "x": float(ln.get("x", 0.5)),
                                   "y": float(ln.get("y", 0.5)) * H, "anchor": ln.get("anchor", "mm"),
                                   "color": ln.get("color"), "family": ln.get("family"),
                                   "weight": ln.get("weight", "ExtraBold"), "role": ln.get("role", "title"),
                                   "stroke": ln.get("stroke", 0), "shadow": ln.get("shadow", 0.6)})
            lg = cv.get("logo_box")
            if logo and os.path.exists(logo):
                hh = int(H * float((lg or {}).get("h", 0.16)))
                L = self._logo_layer(logo, hh)
                if L:
                    x = float((lg or {}).get("x", 0.5)) * W - L[1].shape[1] / 2
                    yy = float((lg or {}).get("y", 0.15)) * H - L[1].shape[0] / 2
                    self.logo = (L[0], L[1], x, yy)
        words_by_line = [ln["text"].split() for ln in lines_spec]
        tm = word_times(words_by_line, sents, self.a, self.b)
        grad = k.number_style().get("grad")
        for li, ln in enumerate(lines_spec):
            fam = ln.get("family") or k.head_family
            wt = ln.get("weight") or "ExtraBold"
            px = int(H * ln["size"])
            role = ln.get("role")
            col = ln.get("color") or (k.t["accent"] if role in ("title", "kicker") else k.t.get("text"))
            g = tuple(grad) if (grad and not ln.get("color") and role == "title") else None
            if role == "kicker":
                col = k.t.get("text")
            ws = ln["text"].split()
            space = D.text_w(" ", px, wt, fam)
            widths = [D.text_w(w, px, wt, fam) for w in ws]
            total = sum(widths) + space * (len(ws) - 1)
            anchor = ln.get("anchor", "mm")
            x0 = ln["x"] * W - (total / 2 if anchor[0] == "m" else (total if anchor[0] == "r" else 0))
            kieu = "bay" if li % 2 == 0 else "len"
            for j, w in enumerate(ws):
                im, al, ox, oy = D.text_layer(w, px, D.hexrgb(col), wt, fam, g, int(ln.get("stroke") or 0),
                                              (0, 0, 0), float(ln.get("shadow", 0.6) if k.dark or self.mode == "nen"
                                                               else 0.0), "lm")
                self.words.append((im, al, x0 - ox, ln["y"] - oy, tm[li][j], kieu, li, role))
                x0 += widths[j] + space
            if role == "kicker" and ws:        # nền viên thuốc cho nhãn phần
                pw, ph = int(total + H * 0.06), int(px * 1.6)
                m = D.rounded_mask(pw, ph, ph // 2)
                rgb = k.fill(ph, pw, k.t["title"].get("bg", "accent")).astype(np.uint8)
                self.decos.append((rgb, m, ln["x"] * W - pw / 2, ln["y"] - ph / 2, "pill", tm[li][0] - 0.3))
                # chữ trên viên thuốc đổi sang màu chữ của viên
                fg = D.hexrgb(k.t["title"].get("fg", "#1b1b1b") if k.t["title"].get("fg") not in ("accent",)
                              else k.t["accent"])
                for q in range(len(self.words) - len(ws), len(self.words)):
                    im, al, x, y, tt, kv, l2, rl = self.words[q]
                    im2 = np.empty_like(im)
                    im2[:] = fg
                    self.words[q] = (im2, al, x, y, tt, "len", l2, rl)

    def _prep_deco(self):
        """Hình trang trí hai bên của mẫu bìa: vẽ bằng mã theo màu của mẫu."""
        k = self.kit
        W, H = k.W, k.H
        h = int(H * (0.7 if not k.portrait else 0.35))
        w = int(h * 0.45)
        from PIL import ImageDraw
        m = Image.new("L", (w, h), 0)
        d = ImageDraw.Draw(m)
        lw = max(2, k.px(5))
        for j in range(7):            # các cánh cong lồng nhau
            x0 = w * (0.1 + j * 0.06)
            d.arc([x0, h * 0.05 + j * h * 0.03, w * 2.2 - x0, h * 0.95 - j * h * 0.03], 120, 240, fill=255, width=lw)
        d.line([(w * 0.92, h * 0.1), (w * 0.92, h * 0.9)], fill=180, width=lw)
        al = (np.asarray(m, np.float32) / 255) * 0.85
        rgb = k.fill(h, w, "metal").astype(np.uint8)
        y = (H - h) / 2 + (H * 0.06 if not k.portrait else H * 0.1)
        self.decos.append((rgb, al, W * 0.03, y, "trai", self.a + 0.1))
        self.decos.append((rgb[:, ::-1].copy(), al[:, ::-1].copy(), W * 0.97 - w, y, "phai", self.a + 0.1))

    def _prep_boc(self, cv, sents):
        k = self.kit
        W, H = k.W, k.H
        self.bg = self._img(cv["clean_bg"], W, H, 1.09)
        try:
            ow, oh = Image.open(cv["clean_bg"]).size
        except Exception:  # noqa: BLE001
            ow, oh = W, H
        # bìa gốc cắt đầy khung; quy đổi toạ độ lớp theo cùng phép cắt (phóng 1.09 lúc đầu)
        s = max(W * 1.09 / ow, H * 1.09 / oh)
        offx, offy = (ow * s - W * 1.09) / 2, (oh * s - H * 1.09) / 2
        self.map = (s, offx, offy)
        texts = [L for L in cv.get("layers") or [] if L.get("kind") == "text"]
        nlines = max([L.get("line", 0) for L in texts] + [0]) + 1
        words_by_line = [[L.get("text", "") or "x" for L in sorted([z for z in texts if z.get("line", 0) == li],
                                                                     key=lambda z: z.get("word", 0))]
                         for li in range(nlines)]
        tm = word_times(words_by_line, sents, self.a, self.b)
        for L in cv.get("layers") or []:
            if not L.get("path") or not os.path.exists(L["path"]) or L.get("off"):
                continue
            a = np.asarray(Image.open(L["path"]).convert("RGBA"))
            bx, by, bw, bh = L["box"]          # theo điểm ảnh của bìa gốc
            nw, nh = max(1, int(round(bw * s))), max(1, int(round(bh * s)))
            a = cv2.resize(a, (nw, nh), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
            rgb, al = a[..., :3].copy(), a[..., 3].astype(np.float32) / 255
            x, y = bx * s - offx, by * s - offy          # toạ độ trên nền (nền rộng 1,09 lần khung)
            kind = L.get("kind")
            if kind == "logo":
                self.logo = (rgb, al, x, y)
            elif kind == "text":
                li, wj = L.get("line", 0), L.get("word", 0)
                order = sorted([z for z in texts if z.get("line", 0) == li], key=lambda z: z.get("word", 0))
                j = order.index(L) if L in order else 0
                t_ = tm[li][j] if li < len(tm) and j < len(tm[li]) else self.a + 1
                self.words.append((rgb, al, x, y, t_, "bay" if li % 2 == 0 else "len", li, "title"))
            else:
                side = "trai" if x + al.shape[1] / 2 < W / 2 else "phai"
                self.decos.append((rgb, al, x, y, side, self.a + 0.1))

    # ------------------------------------------------------------ vẽ
    def _z(self, t):
        return (1.02 + 0.07 * (1 - D.ss((t - self.a) / 9.0))) / 1.09

    def background(self, t):
        k = self.kit
        if self.bg is None:
            return k.background(t)
        W, H = k.W, k.H
        h1, w1 = self.bg.shape[:2]
        m = self._z(t) * W * 1.09 / w1
        M = np.float32([[m, 0, W / 2 - w1 / 2 * m], [0, m, H / 2 - h1 / 2 * m]])
        o = cv2.warpAffine(self.bg, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        D.dust(o, t, 0.8 if k.dark else 0.4, D.hexrgb((k.t.get("particles") or {}).get("color", "#ffdc82")))
        return o

    def _zoom_pos(self, x, y, w, h, t):
        """Lớp của bìa bóc nằm trên nền đang phóng chậm: đổi toạ độ nền ra toạ độ khung."""
        if self.mode != "boc" or self.bg is None:
            return x, y, 1.0
        k = self.kit
        h1, w1 = self.bg.shape[:2]
        m = self._z(t) * k.W * 1.09 / w1
        X = k.W / 2 + (x + w / 2 - w1 / 2) * m - w / 2
        Y = k.H / 2 + (y + h / 2 - h1 / 2) * m - h / 2
        return X, Y, m

    def frame(self, t):
        k = self.kit
        o = self.background(t)
        if self.fallback:
            D.glow(o, k.W / 2, k.H * 0.45, k.W * 0.35, k.H * 0.3, 0.08 * (1 + 0.4 * np.sin(t * 1.3)))
            return o
        s = t - self.a
        # hình trang trí trượt vào từ hai bên
        for rgb, al, x, y, side, t0 in self.decos:
            u = D.eo((t - t0) / 1.1)
            if u <= 0:
                continue
            if side == "pill":
                uu = (t - t0) / 0.55
                if uu > 0:
                    h_, w_ = al.shape
                    D.put(o, rgb, al, x, y, D.cl(uu * 3), 0.3 + 0.7 * D.back(uu))
                continue
            gy = 5 * k.u * np.sin(t * 1.3) * (1 if side == "trai" else -1)
            dx = (-1 if side == "trai" else 1) * k.px(420) * (1 - u)
            X, Y, z = self._zoom_pos(x + dx, y + k.px(130) * (1 - u) + gy, al.shape[1], al.shape[0], t)
            D.put(o, rgb, al, X, Y, u, z)
        # logo hiện trước: phóng từ lớn về, loé sáng
        if self.logo is not None:
            rgb, al, x, y = self.logo
            tl = self.a + 0.3
            u = (t - tl) / 0.9
            if u > 0:
                X, Y, z = self._zoom_pos(x, y, al.shape[1], al.shape[0], t)
                cx, cy = X + al.shape[1] / 2, Y + al.shape[0] / 2
                f = np.exp(-((t - tl - 0.5) / 0.35) ** 2)
                if k.dark:
                    D.glow(o, cx, cy, k.px(230), k.px(210), 0.75 * f + 0.16 * D.ss(u) * (1 + 0.3 * np.sin(t * 2)))
                D.put(o, rgb, al, X, Y, D.cl(u * 3), (2.6 - 1.6 * D.back(u)) * z)
                if k.dark:
                    D.glow(o, cx, cy, k.px(900) * D.eo(u) + 1, k.px(7), 0.9 * f)
        # từng từ bay vào hoặc trồi lên
        lines_t = {}
        for rgb, al, x, y, t0, kieu, li, role in self.words:
            u = (t - t0) / 0.55
            if u <= 0:
                continue
            X, Y, z = self._zoom_pos(x, y, al.shape[1], al.shape[0], t)
            lines_t.setdefault(li, []).append((X, Y, al, t0))
            if kieu == "len":
                D.put(o, rgb, al, X, Y + k.px(70) * (1 - D.eo(u)), D.cl(u * 2), z)
            else:
                d = (1 if x + al.shape[1] / 2 > k.W / 2 else -1) * k.px(110) * (1 - D.eo(u))
                D.put(o, rgb, al, X + d, Y, D.cl(u * 2.2), (1 + 0.5 * (1 - D.eo(u))) * z)
        # vệt sáng lướt qua dòng chữ lớn sau khi hiện đủ
        if k.dark:
            for li, ws in lines_t.items():
                last = max(w[3] for w in ws)
                q = (t - last - 0.9) / 1.2
                if 0 < q < 1:
                    xa = min(w[0] for w in ws)
                    xb = max(w[0] + w[2].shape[1] for w in ws)
                    cx = xa - k.px(200) + (xb - xa + k.px(400)) * q
                    yc = np.mean([w[1] + w[2].shape[0] / 2 for w in ws])
                    D.glow(o, cx, yc, k.px(70), k.px(40), 0.35, (255, 240, 200))
        _ = s
        return o
