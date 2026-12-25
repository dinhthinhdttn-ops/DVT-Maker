"""Bộ dựng Video thuyết minh. Cùng giao diện với bộ dựng bàn hồ sơ: W, H, fps, duration, frame(t), audio_plan(),
groups. frame(t) chỉ phụ thuộc t (điều kiện để dựng song song nhiều tiến trình)."""
from __future__ import annotations

import hashlib
import json
import os

import cv2
import numpy as np
from PIL import Image

from . import blocks as B
from . import draw as D
from .covers import Cover
from .kit import Kit
from .layouts import DRAW, Ctx
from .sources import Sources
from .themes import resolve as resolve_theme
from .timing import resolve, scene_bounds, sentence_index

VERSION = "m1"


class MediaRenderer:
    def __init__(self, plan: dict, ratio: str, scale: float = 1.0, cache_dir: str | None = None):
        self.plan = plan
        self.ratio = ratio
        W, H = (1920, 1080) if ratio == "16x9" else (1080, 1920)
        self.W, self.H = int(W * scale) // 2 * 2, int(H * scale) // 2 * 2
        self.fps = int(plan.get("fps", 30))
        self.theme = resolve_theme(plan.get("theme_data"), plan.get("theme", ""))
        self.kit = Kit(self.theme, self.W, self.H)
        self.cache_dir = cache_dir
        self._disk_bg()
        self.src = Sources()
        self.brand = plan.get("brand") or {}
        self.voice_dur = float(plan["timeline"]["duration"])
        self.credits = plan.get("credits") or {}
        self.credits_dur = float(plan.get("credits_dur", 0.0) if self.credits.get("sections") else 0.0)
        self.duration = self.voice_dur + self.credits_dur
        self.idx = sentence_index(plan)
        self.bounds = scene_bounds(plan)
        scenes = plan["scenes"]
        self.sents_of = []
        for i, sc in enumerate(scenes):
            ids = {str(x.get("id")) for x in sc.get("say") or [] if isinstance(x, dict)}
            self.sents_of.append([s for s in plan["timeline"]["sentences"]
                                  if str(s.get("id")) in ids or (not ids and s.get("scene") == i)])
        self.groups = []
        for i, (sc, (a, b)) in enumerate(zip(scenes, self.bounds)):
            self._resolve_times(sc, a, b)
            self.groups.append({"i": i, "start": a, "end": b, "scene": sc, "style": sc.get("layout", "anh_lon")})
        self.trans = self._transitions()
        self.subtitles = bool(plan.get("subtitles", self.theme.get("subtitles", False)))
        self.layout_squash = (1 - 120 / 1080) if (self.subtitles and ratio == "16x9") else 1.0
        self.subs = []
        if self.subtitles:
            from ..scene import split_for_subs
            cover_ids = {str(x.get("id")) for sc in plan.get("scenes") or [] if sc.get("layout") in ("bia", "ket")
                         for x in sc.get("say") or []}
            for s in plan["timeline"]["sentences"]:
                if str(s.get("id")) in cover_ids:
                    continue          # bìa đã có chữ to, không cần phụ đề lặp lại
                for txt, a, b in split_for_subs(s.get("text", ""), s["start"], s["end"],
                                                84 if ratio == "16x9" else 40):
                    self.subs.append((a, b, txt, s.get("keywords") or []))
        self._sub_cache = {}
        self._covers = {}
        self._credit_img = None
        self.logo = None
        if self.brand.get("logo") and os.path.exists(self.brand["logo"]) and plan.get("corner_logo", True):
            try:
                lg = Image.open(self.brand["logo"]).convert("RGBA")
                lw = int(self.W * (0.07 if ratio == "16x9" else 0.12))
                lg = lg.resize((lw, max(1, int(lg.height * lw / lg.width))), Image.LANCZOS)
                a = np.asarray(lg)
                self.logo = (a[..., :3].copy(), a[..., 3].astype(np.float32) / 255 * 0.8)
            except Exception:  # noqa: BLE001
                self.logo = None

    # ------------------------------------------------------------ chuẩn bị
    def _disk_bg(self):
        """Nền tĩnh vẽ một lần, lưu đệm trên đĩa cho các tiến trình con."""
        if not self.cache_dir:
            return
        key = hashlib.sha1(json.dumps([VERSION, self.theme.get("bg"), self.W, self.H], sort_keys=True)
                           .encode()).hexdigest()[:16]
        p = os.path.join(self.cache_dir, f"media_bg_{key}.png")
        if os.path.exists(p):
            try:
                a = np.asarray(Image.open(p).convert("RGB"))
                self.kit.c[("bg",)] = a
                return
            except Exception:  # noqa: BLE001
                pass
        a = self.kit.background_base()
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
            tmp = p + ".tmp.png"
            Image.fromarray(a).save(tmp)
            os.replace(tmp, p)
        except OSError:
            pass

    def _resolve_times(self, sc, a, b):
        """Đổi mốc (câu, tỉ lệ) ra giây cho cảnh quay, mục số liệu, dòng bảng."""
        for k, sh in enumerate(sc.get("shots") or []):
            sh["_t"] = resolve(sh.get("at"), self.idx, a if k == 0 else None)
            if sh["_t"] is None:
                sh["_t"] = a + (b - a) * k / max(1, len(sc["shots"]))
        last = max(a + 0.4, b - 1.8)      # số cuối trong cảnh cần ít nhất 1,8 giây trước khi chuyển cảnh
        for bl in sc.get("blocks") or []:
            for key in ("items", "rows", "steps", "points", "moves"):
                for it in bl.get(key) or []:
                    if isinstance(it, dict) and it.get("at") is not None:
                        v = resolve(it.get("at"), self.idx, None)
                        it["_t"] = None if v is None else min(max(v, a + 0.3), last)
                    if isinstance(it, dict) and it.get("at2") is not None:      # lúc hiện câu trả lời (hỏi đáp)
                        v = resolve(it.get("at2"), self.idx, None)
                        it["_t2"] = None if v is None else min(max(v, a + 0.6), last)

    def _transitions(self):
        tr = self.theme.get("transitions") or {}
        out = [None]
        for i in range(1, len(self.groups)):
            sc, prev = self.groups[i]["scene"], self.groups[i - 1]["scene"]
            kind = sc.get("transition") or ""
            if not kind or kind == "auto":
                if sc.get("layout") in ("bia", "ket") or sc.get("part") != prev.get("part"):
                    kind = tr.get("part", "sang")
                elif sc.get("layout") == "tran" or prev.get("layout") == "tran":
                    kind = "sang" if tr.get("part") == "sang" else tr.get("normal", "mo")
                else:
                    kind = tr.get("normal", "mo")
            d = float(tr.get("dur", 0.7))
            if kind in ("sang", "lat"):
                d = max(d, 0.95)
            if kind == "mo" and (sc.get("layout") == "tran" or prev.get("layout") == "tran"):
                d = max(d, 1.1)
            out.append((kind, d))
        return out

    # ------------------------------------------------------------ vẽ
    def placeholder(self, w, h, title=""):
        key = ("ph", w, h)

        def make():
            a = D.linear(h, w, "#3a3f4a", "#1f232b").astype(np.uint8)
            D.put_text(a, "Chưa có ảnh", w / 2, h / 2, max(12, h // 12), "#9aa3b2", "Bold", "montserrat", "mm")
            return a
        return self.kit.c.get_or(key, make)

    def paper(self, w, h):
        def make():
            r = np.random.default_rng(5)
            n = cv2.GaussianBlur(r.normal(0, 1, (h, w)).astype(np.float32), (0, 0), 2) * 9 + \
                cv2.resize(r.normal(0, 1, (12, 20)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC) * 3.5
            im = np.clip(np.array([246, 232, 200], np.float32) + n[..., None], 0, 255).astype(np.uint8)
            m1, m2 = self.kit.px(9), self.kit.px(17)
            cv2.rectangle(im, (m1, m1), (w - m1, h - m1), (196, 142, 52), max(1, self.kit.px(3)))
            cv2.rectangle(im, (m2, m2), (w - m2, h - m2), (214, 170, 90), 1)
            return im
        return self.kit.c.get_or(("paper", w, h), make)

    def _rod(self, h, w):
        def make():
            x = (np.arange(w) + 0.5) / w * 2 - 1
            sh = np.sqrt(np.clip(1 - x * x, 0, 1))
            g = 0.30 + 0.75 * sh + 0.35 * np.exp(-((x + 0.35) / 0.16) ** 2)
            met = self.kit.fill(h, 1, "metal")[:, 0]
            im = np.clip(met[:, None, :] * g[None, :, None] * 0.85, 0, 255).astype(np.uint8)
            al = np.ones((h, w), np.float32)
            return im, al
        return self.kit.c.get_or(("rod", h, w), make)

    def scroll(self, o, g, mo):
        """Tờ giấy g mở ra từ giữa, hai trục cuộn hai bên; mo 0..1."""
        k = self.kit
        GH, GW = g.shape[:2]
        c = GW / 2 * mo
        x0, x1 = int(k.W / 2 - c), int(k.W / 2 + c)
        y0 = (k.H - GH) // 2
        if x1 - x0 > 4:
            s = int(GW / 2 - c)
            p = g[:, s:s + x1 - x0].copy()
            kk = min(k.px(70), (x1 - x0) // 2)
            if kk > 3:
                q = np.linspace(0.5, 1, kk)[None, :, None]
                p[:, :kk] = (p[:, :kk] * q).astype(np.uint8)
                p[:, -kk:] = (p[:, -kk:] * q[:, ::-1]).astype(np.uint8)
            o[y0:y0 + GH, x0:x0 + p.shape[1]] = p[:, :max(0, min(p.shape[1], k.W - x0))]
        rh = GH + k.px(94)
        wd = int(k.px(74) * (1 + 0.35 * (1 - mo)))
        im, al = self._rod(rh, wd)
        yr = (k.H - rh) // 2
        for xx in (k.W / 2 - c - wd * 0.62, k.W / 2 + c - wd * 0.38):
            D.put(o, np.zeros_like(im), cv2.GaussianBlur(al, (0, 0), 9) * 0.45, xx + k.px(10), yr + k.px(8))
            D.put(o, im, al, xx, yr)

    def cover(self, i):
        if i not in self._covers:
            g = self.groups[i]
            self._covers[i] = Cover(self, g["scene"], g["start"], g["end"], self.sents_of[i])
        return self._covers[i]

    def scene_img(self, i, t):
        g = self.groups[i]
        sc = g["scene"]
        lay = sc.get("layout", "anh_lon")
        if lay in ("bia", "ket"):
            return self.cover(i).frame(t)
        if lay == "tran":
            o = np.zeros((self.H, self.W, 3), np.uint8)
        else:
            o = self.kit.background(t)
        DRAW.get(lay, DRAW["anh_lon"])(Ctx(self, i, sc, g["start"], g["end"]), o, t)
        return o

    def scene_index(self, t):
        k = 0
        for i, g in enumerate(self.groups):
            if t >= g["start"] - 1e-6:
                k = i
        return k

    def frame(self, t):
        if t >= self.voice_dur and self.credits_dur > 0:
            return self.credits_frame(t)
        i = self.scene_index(t)
        o = None
        for q in (i, i + 1):
            if 1 <= q < len(self.groups) and self.trans[q]:
                kind, d = self.trans[q]
                e = self.groups[q]["start"]
                if abs(t - e) < d / 2:
                    o = D.transition(self.scene_img(q - 1, t), self.scene_img(q, t), (t - e) / d + 0.5, kind,
                                     self.kit.col("accent"))
                    break
        if o is None:
            o = self.scene_img(i, t)
        o = np.ascontiguousarray(o)
        self.overlays(o, t)
        v = min(1.0, t / 0.6, (self.duration - t) / 1.5 if self.credits_dur <= 0 else 1.0)
        if v < 1:
            o = cv2.convertScaleAbs(o, alpha=max(0.0, v))
        return o

    def overlays(self, o, t):
        W, H = self.W, self.H
        if self.subs and t < self.voice_dur:
            from ..scene import blend, subtitle_image
            for a, b, txt, kw in self.subs:
                if a - 0.05 <= t < b + 0.05:
                    k = min(1.0, (t - a + 0.05) / 0.15, (b + 0.05 - t) / 0.15)
                    simg = self._sub_cache.get(txt)
                    if simg is None:
                        simg = np.array(subtitle_image(txt, kw, W, self.kit.col("accent"),
                                                       None if self.ratio == "16x9" else max(22, int(W * 0.05))),
                                        np.float32)
                        self._sub_cache[txt] = simg
                        if len(self._sub_cache) > 12:
                            self._sub_cache.pop(next(iter(self._sub_cache)))
                    yb = int(H * (0.965 if self.ratio == "16x9" else 0.88))
                    blend(o, simg, (W - simg.shape[1]) // 2, yb - simg.shape[0], k)
                    break
        if self.logo is not None and t < self.voice_dur:
            g = self.groups[self.scene_index(t)]
            if g["scene"].get("layout") not in ("bia", "ket"):
                im, al = self.logo
                m = int(W * 0.022)
                pos = self.brand.get("logo_pos", "tr")
                x = W - al.shape[1] - m if "r" in pos else m
                y = m if "t" in pos else H - al.shape[0] - m
                D.put(o, im, al, x, y, 0.9)

    def credits_frame(self, t):
        if self._credit_img is None:
            o = self.kit.background(0.0)
            k = self.kit
            y = k.H * 0.16
            D.put_text(o, self.credits.get("title", "Nguồn tham khảo"), k.W / 2, y, k.px(54), k.t["accent"],
                       "ExtraBold", k.head_family, "mm", grad=k.number_style().get("grad"))
            y += k.px(90)
            for sec in self.credits.get("sections") or []:
                lines = [x for x in sec.get("lines") or [] if x][:6]
                if not lines:
                    continue
                D.put_text(o, sec.get("head", ""), k.W / 2, y, k.px(32), k.t.get("text"), "Bold", k.body_family, "mm")
                y += k.px(50)
                for ln in lines:
                    for part in D.wrap(ln, k.W * 0.8, k.px(26), "SemiBold", k.body_family, 2):
                        D.put_text(o, part, k.W / 2, y, k.px(26), k.t.get("muted"), "SemiBold", k.body_family, "mm")
                        y += k.px(38)
                y += k.px(24)
            if self.credits.get("footer"):
                D.put_text(o, self.credits["footer"], k.W / 2, k.H - k.px(70), k.px(24), k.t.get("muted"), "SemiBold",
                           k.body_family, "mm")
            self._credit_img = o
        a = D.ss((t - self.voice_dur) / 0.8)
        last = self.scene_img(len(self.groups) - 1, min(t, self.voice_dur - 0.01))
        o = cv2.addWeighted(last, 1 - a, self._credit_img, a, 0)
        f = D.cl((self.duration - t) / 0.8)
        return cv2.convertScaleAbs(o, alpha=f) if f < 1 else o

    # ------------------------------------------------------------ âm thanh
    def audio_plan(self) -> dict:
        cuts = []
        for i in range(1, len(self.groups)):
            if self.trans[i]:
                kind, _ = self.trans[i]
                if kind == "lat":
                    cuts.append([self.groups[i]["start"], "flip"])
                elif kind in ("sang", "truot"):
                    cuts.append([self.groups[i]["start"], "dip"])
        return {"duration": self.duration, "voice_duration": self.voice_dur, "fps": self.fps, "hits": [],
                "type_chars": [], "typed_text": "",
                "scene_starts": [g["start"] for g in self.groups], "end_scene": self.groups[-1]["end"],
                "transitions": [], "cuts": cuts, "scene_sfx": [[] for _ in self.groups],
                "scene_styles": [g["style"] for g in self.groups]}


def warm(plan: dict, ratio: str, cache: str, scales=(0.25, 2 / 3, 1.0)) -> None:
    """Vẽ sẵn nền cho các cỡ hay dùng (nháp, 720p, 1080p)."""
    for s in scales:
        MediaRenderer(plan, ratio, scale=s, cache_dir=cache)
