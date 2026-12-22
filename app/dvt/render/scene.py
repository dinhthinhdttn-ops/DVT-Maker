"""Bộ dựng kiểu hồ sơ 2.5D: giấy phẳng trên mặt bàn, camera 3D bay liên tục giữa các nhóm đạo cụ.

Lấy từ skill DVT Crime Doc (render.py) và mở rộng: 6 kiểu dựng (tấm nền riêng), 6 tông màu chuyển mượt,
6 kiểu camera, kiểu khung (toàn nhóm, cận, chia đôi, ảnh lớn, thẻ chữ), 4 kiểu chuyển cảnh, đạo cụ động
(máy chữ, biểu đồ mọc dần, bản đồ có đường đi, dòng thời gian, màn hình, bảng tô dòng), đạo cụ tự phát sáng,
phụ đề theo câu có từ khoá nổi màu, viền đen cảnh kịch tính, logo kênh và màn hình nguồn cuối video.

Mọi thứ trong một khung hình chỉ phụ thuộc thời điểm t, nên có thể chia video thành nhiều đoạn và dựng song
song trong nhiều tiến trình con, mỗi tiến trình dựng lại thế giới từ cùng một kế hoạch (plan).
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from collections import OrderedDict

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import props
from ..story.styles import TONES

cv2.setNumThreads(1)

LAMP_SIGMA, LAMP_OFFSET, FILL_SIGMA, FILL_GAIN = 17.0, (-7.0, 8.0), 85.0, 0.10
VFOV_LAND, VFOV_PORT = 38.0, 58.0
GRID_DX, GRID_DY, COLS = 82.0, 70.0, 4
TONE_XFADE = 1.6


def smoothstep(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def smoother(t):
    t = min(1.0, max(0.0, t))
    return t * t * t * (t * (t * 6 - 15) + 10)


def lerp(a, b, u):
    return a + (b - a) * u


# ------------------------------------------------------------------ kết cấu đạo cụ (lưu đệm ra đĩa)
class TexCache:
    """Ảnh đạo cụ lưu thành PNG theo mã băm nội dung: tiến trình con và lần dựng sau không phải vẽ lại."""

    def __init__(self, folder: str | None):
        self.folder = folder
        if folder:
            os.makedirs(folder, exist_ok=True)

    def key(self, spec, seed, kw) -> str:
        raw = json.dumps([spec, seed, kw], ensure_ascii=False, sort_keys=True, default=str)
        mt = ""
        for k in ("image",):
            pth = spec.get(k) if isinstance(spec, dict) else None
            if pth and os.path.exists(pth):
                mt += str(os.path.getmtime(pth))
        return hashlib.sha1((raw + mt + "v3").encode("utf-8")).hexdigest()[:20]

    def get(self, spec, seed, fn, **kw):
        if not self.folder:
            return fn()
        k = self.key(spec, seed, kw)
        meta = os.path.join(self.folder, k + ".json")
        png = os.path.join(self.folder, k + ".png")
        if os.path.exists(meta) and os.path.exists(png):
            try:
                w, h = json.load(open(meta))
                return Image.open(png), w, h
            except Exception:  # noqa: BLE001
                pass
        img, w, h = fn()
        try:
            img.save(png, compress_level=1)
            json.dump([w, h], open(meta, "w"))
        except OSError:
            pass
        return img, w, h


def pyramid(img) -> list:
    """RGBA uint8, màu đã nhân alpha; mỗi tầng nhỏ đi một nửa."""
    a = np.array(img.convert("RGBA"), np.uint16)
    a[..., :3] = a[..., :3] * a[..., 3:4] // 255
    a = a.astype(np.uint8)
    lv = [a]
    while min(lv[-1].shape[:2]) > 48:
        lv.append(cv2.pyrDown(lv[-1]))
    return lv


class Prop:
    def __init__(self, w, h, x, y, angle, z, name="", loader=None, emissive=False):
        self.name, self.w, self.h, self.x, self.y, self.angle, self.z = name, w, h, x, y, angle, z
        a = math.radians(angle)
        ca, sa = math.cos(a), math.sin(a)
        loc = np.array([[-w / 2, h / 2], [w / 2, h / 2], [w / 2, -h / 2], [-w / 2, -h / 2]])
        rot = loc @ np.array([[ca, sa], [-sa, ca]])
        self.corners = np.c_[rot + [x, y], np.full(4, z)]
        self.loader = loader          # () -> PIL image
        self.alt_loader = None
        self.alt_from = 1e9
        self.dynamic = None           # (kind, spec, seed, group)
        self.emissive = emissive


# ------------------------------------------------------------------ camera
class Cam:
    def __init__(self, T, D, yaw, pitch, roll, W, H, vfov):
        self.W, self.H = W, H
        self.F = (H / 2) / math.tan(math.radians(vfov) / 2)
        cp = math.cos(math.radians(pitch))
        y, p = math.radians(yaw), math.radians(pitch)
        T = np.array([T[0], T[1], 0.0])
        self.C = T + D * np.array([cp * math.cos(y), cp * math.sin(y), math.sin(p)])
        f = T - self.C
        f /= np.linalg.norm(f)
        r = np.cross(f, [0, 0, 1.0])
        if np.linalg.norm(r) < 1e-6:
            r = np.array([1.0, 0, 0])
        r /= np.linalg.norm(r)
        u = np.cross(r, f)
        ro = math.radians(roll)
        r, u = r * math.cos(ro) + u * math.sin(ro), u * math.cos(ro) - r * math.sin(ro)
        self.R = np.stack([r, u, f])
        self.K = np.array([[self.F, 0, W / 2], [0, -self.F, H / 2], [0, 0, 1.0]])
        A = np.c_[self.R[:, 0], self.R[:, 1], -self.R @ self.C]
        self.M = self.K @ A
        self.Minv = np.linalg.inv(self.M)
        self.focus = D

    def project(self, P):
        d = (P - self.C) @ self.R.T
        z = d[:, 2]
        return np.c_[self.W / 2 + self.F * d[:, 0] / z, self.H / 2 - self.F * d[:, 1] / z], z


# ------------------------------------------------------------------ bố cục
def scene_times(scenes, sents, duration):
    """Khoảng thời gian từng cảnh theo các câu của nó."""
    out = []
    for i, sc in enumerate(scenes):
        ss = [s for s in sents if s.get("scene") in (i, sc.get("id"))]
        if ss:
            out.append((ss[0]["start"], ss[-1]["end"], ss))
        else:
            out.append((None, None, []))
    # cảnh không có câu: chia đều chỗ trống
    for i, (a, b, ss) in enumerate(out):
        if a is None:
            prev_end = out[i - 1][1] if i else 0.0
            nxt = next((o[0] for o in out[i + 1:] if o[0] is not None), duration)
            out[i] = (prev_end + 0.2, max(prev_end + 1.5, (prev_end + nxt) / 2), [])
    return out


def build_world(plan, tex: TexCache):
    scenes = plan["scenes"]
    sents = plan["timeline"]["sentences"]
    duration = plan["timeline"]["duration"]
    rng = np.random.default_rng(int(plan.get("seed", 7)))
    times = scene_times(scenes, sents, duration)
    groups = []
    for i, sc in enumerate(scenes):
        r, c = divmod(i, COLS)
        if r % 2:
            c = COLS - 1 - c
        gx = c * GRID_DX + rng.uniform(-6, 6)
        gy = -r * GRID_DY + rng.uniform(-5, 5)
        sid = str(sc.get("id", i))
        main = dict(sc.get("main") or {"type": "note", "title": sc.get("title", ""), "lines": []})
        if main.get("type") == "polaroid" and sc.get("image") and not main.get("image"):
            main["image"] = sc["image"]
        if main.get("type") == "photo" and sc.get("image") and not main.get("image"):
            main["image"] = sc["image"]
        seed = sid + "0"
        img0, w, h = tex.get(main, seed, lambda m=main, s=seed: props.build(m, s))
        ang = float(rng.uniform(-6, 6))
        if main.get("type") in ("typewriter", "screen", "map", "board", "causemap", "timeline", "notebook"):
            ang = float(rng.uniform(-2.5, 2.5))
        if sc.get("camera") == "topdown":
            ang *= 0.3
        mp = Prop(w, h, gx, gy, ang, 0.4, sid + ":main", emissive=main.get("type") in props.EMISSIVE)
        mp.loader = (lambda im=img0: im)
        t = main.get("type")
        if t in props.DYNAMIC:
            mp.dynamic = (t, main, seed, i)
        hit = bool(sc.get("hit"))
        if hit and t in ("verdict", "document") and main.get("stamp"):
            unst, _, _ = tex.get(main, seed, lambda m=main, s=seed: props.build(m, s, stamped=False), stamped=False)
            mp.alt_loader = mp.loader
            mp.loader = (lambda im=unst: im)
        items = [mp]
        x0, x1, y0, y1 = gx - w / 2, gx + w / 2, gy - h / 2, gy + h / 2
        split = sc.get("frame") == "split"
        for k, ex in enumerate((sc.get("extras") or [])[:3]):
            ex = dict(ex)
            if ex.get("type") in ("polaroid", "photo") and sc.get("image") and not ex.get("image") and k == 0 \
                    and main.get("type") not in ("polaroid", "photo"):
                ex["image"] = sc["image"]
            es = sid + str(k + 1)
            eimg, ew, eh = tex.get(ex, es, lambda e=ex, s=es: props.build(e, s))
            side = 1 if (k % 2 == 0 or split) else -1
            if split:
                ex_x = gx + w / 2 + ew / 2 + 1.5 + (k * (ew + 1.5))
                ex_y = gy
            else:
                ex_x = gx + side * (w / 2 + ew / 2 + 0.5)
                ex_y = gy + rng.uniform(-h * 0.25, h * 0.2)
            ep = Prop(ew, eh, ex_x, ex_y, 0 if split else float(rng.uniform(-10, 10)), 0.8 + 0.2 * k,
                      sid + f":x{k}", emissive=ex.get("type") in props.EMISSIVE)
            ep.loader = (lambda im=eimg: im)
            if ex.get("type") in props.DYNAMIC:
                ep.dynamic = (ex["type"], ex, es, i)
            items.append(ep)
            x0, x1 = min(x0, ex_x - ew / 2), max(x1, ex_x + ew / 2)
            y0, y1 = min(y0, ex_y - eh / 2), max(y1, ex_y + eh / 2)
        # tấm nền theo kiểu dựng
        style = sc.get("style", "desk")
        bw, bh = (x1 - x0) + 14, (y1 - y0) + 12
        bd = None
        if style in ("board", "screen", "newsroom", "notebook") and t not in ("board", "causemap"):
            bdk = {"style": style, "w": round(bw), "h": round(bh)}
            res = tex.get(bdk, sid + "bd", lambda st=style, s=sid, a=round(bw), b=round(bh):
                          props.backdrop(st, s + "bd", a, b) or props.backdrop("newsroom", s, a, b))
            bimg, bww, bhh = res
            bd = Prop(bww, bhh, (x0 + x1) / 2, (y0 + y1) / 2, float(rng.uniform(-1.5, 1.5)), 0.15, sid + ":bd")
            bd.loader = (lambda im=bimg: im)
        a, b, ss = times[i]
        groups.append({"id": sid, "i": i, "items": items, "main": mp, "backdrop": bd, "bbox": (x0, y0, x1, y1),
                       "start": a, "end": b, "sents": ss, "scene": sc, "style": style})
    # giấy lót nền rải quanh
    clutter = []
    for i, g in enumerate(groups):
        if g["style"] in ("screen",):
            continue
        gx, gy = g["main"].x, g["main"].y
        for k in range(2 if g["backdrop"] else 3):
            sd = f"scrap{i}{k}"
            img, w, h = tex.get({"scrap": sd}, sd, lambda s=sd: props.scrap(s))
            ang = float(rng.uniform(-35, 35))
            dx, dy = rng.uniform(-34, 34), rng.uniform(-30, 30)
            if abs(dx) < 18 and abs(dy) < 15:
                dx += 24 * np.sign(dx or 1)
            p = Prop(w, h, gx + dx, gy + dy, ang, 0.05 + 0.02 * k, "scrap")
            p.loader = (lambda im=img: im)
            clutter.append(p)
    allp = clutter + [g["backdrop"] for g in groups if g["backdrop"]] + [p for g in groups for p in g["items"]]
    allp.sort(key=lambda p: p.z)
    xs = [g["main"].x for g in groups] or [0]
    ys = [g["main"].y for g in groups] or [0]
    ext = (min(xs) - 170, min(ys) - 150, max(xs) + 170, max(ys) + 170)
    return groups, allp, ext


# ------------------------------------------------------------------ kế hoạch camera
def framing(g, ratio, vfov, W, H, pitch, close=False):
    hf = 2 * math.atan(math.tan(math.radians(vfov) / 2) * W / H)
    m = g["main"]
    if ratio == "9x16" or close:
        bw, bh, cx, cy = m.w * 1.08, m.h * 1.08, m.x, m.y
        fill = 1.0 if ratio == "9x16" else 0.86
    else:
        x0, y0, x1, y1 = g["bbox"]
        bw, bh, cx, cy = (x1 - x0), (y1 - y0), (x0 + x1) / 2, (y0 + y1) / 2
        fill = 0.84
    d1 = bw / (2 * math.tan(hf / 2)) / fill
    d2 = bh * math.sin(math.radians(pitch)) / (2 * math.tan(math.radians(vfov) / 2)) / fill
    return (cx, cy), max(d1, d2)


def scene_poses(g, kind, ratio, vfov, W, H, rng):
    pitch = float(rng.uniform(56, 68))
    yaw = -90 + float(rng.uniform(-14, 14))
    roll = float(rng.uniform(-2.2, 2.2))
    frame = g["scene"].get("frame", "group")
    close = frame in ("close", "title", "photo")
    (cx, cy), D = framing(g, ratio, vfov, W, H, pitch, close=close)
    drift = rng.uniform(-1, 1, 2) * 2.5
    m = g["main"]
    if kind == "pullback":
        (mx, my), Dm = framing(g, ratio, vfov, W, H, pitch, close=True)
        S = dict(x=mx, y=my, D=Dm * 0.78, yaw=yaw, pitch=pitch + 3, roll=roll)
        E = dict(x=cx, y=cy, D=max(D, Dm) * 1.12, yaw=yaw + 4, pitch=pitch - 3, roll=0.0)
    elif kind == "pan":
        (mx, my), Dm = framing(g, ratio, vfov, W, H, pitch, close=True)
        span = m.h * 0.28
        S = dict(x=mx, y=my + span, D=Dm * 0.62, yaw=yaw, pitch=pitch + 4, roll=roll * 0.5)
        E = dict(x=mx, y=my - span, D=Dm * 0.62, yaw=yaw + 2, pitch=pitch + 2, roll=roll * 0.5)
    elif kind == "orbit":
        S = dict(x=cx, y=cy, D=D * 1.05, yaw=yaw - 18, pitch=pitch, roll=roll)
        E = dict(x=cx, y=cy, D=D * 1.0, yaw=yaw + 18, pitch=pitch - 2, roll=-roll)
    elif kind == "topdown":
        S = dict(x=cx - drift[0], y=cy - drift[1], D=D * 1.08, yaw=-90.0, pitch=88.0, roll=0.0)
        E = dict(x=cx + drift[0], y=cy + drift[1], D=D * 0.98, yaw=-90.0, pitch=88.0, roll=0.0)
    else:  # push, punch
        S = dict(x=cx - drift[0], y=cy - drift[1], D=D * 1.14, yaw=yaw - 3, pitch=pitch + 2, roll=roll)
        E = dict(x=cx + drift[0], y=cy + drift[1], D=D * 1.0, yaw=yaw + 3, pitch=pitch - 2, roll=-roll * 0.5)
    return S, E


def plan_camera(groups, duration, ratio, vfov, W, H, seed=11):
    rng = np.random.default_rng(seed)
    poses = []
    last = None
    order = ["push", "pullback", "pan", "orbit", "topdown"]
    for i, g in enumerate(groups):
        kind = g["scene"].get("camera") or order[i % len(order)]
        if kind == last and kind != "punch":           # không dùng một kiểu cho hai cảnh liền nhau
            kind = order[(order.index(kind) + 1) % len(order)] if kind in order else "push"
        last = kind
        g["cam_kind"] = kind
        poses.append(scene_poses(g, kind, ratio, vfov, W, H, rng))
    keys = []
    S0 = poses[0][0]
    high = dict(S0, D=S0["D"] * 2.4, pitch=82, yaw=S0["yaw"] - 25, roll=0)
    arrive0 = max(0.6, min(1.8, groups[0]["start"] - 0.2))
    keys.append((0.0, arrive0, high, S0, "fly"))
    for i, g in enumerate(groups):
        S, E = poses[i]
        hold0 = arrive0 if i == 0 else g["start"] + (0.15 if g["trans_in"] == "fly" else 0.0)
        if i + 1 < len(groups):
            nxt = groups[i + 1]
            if nxt["trans_in"] == "fly":
                tr0 = max(hold0 + 0.6, nxt["start"] - 1.15)
            else:
                tr0 = max(hold0 + 0.3, nxt["start"])
            hold1 = tr0
        else:
            hold1 = min(duration - 0.5, max(hold0 + 0.5, g["end"] + 1.2))
        keys.append((hold0, hold1, S, E, "hold"))
        if i + 1 < len(groups):
            if groups[i + 1]["trans_in"] == "fly":
                keys.append((hold1, groups[i + 1]["start"] + 0.15, E, poses[i + 1][0], "fly"))
            else:
                keys.append((hold1, hold1 + 1e-3, E, poses[i + 1][0], "cut"))
    E = poses[-1][1]
    up = dict(E, D=E["D"] * 2.6, pitch=80, yaw=E["yaw"] + 20)
    keys.append((keys[-1][1], max(keys[-1][1] + 0.5, duration), E, up, "out"))
    return keys


def pose_at(keys, t):
    for k in keys:
        t0, t1, A, B, kind = k
        if t <= t1 or k is keys[-1]:
            u = (t - t0) / max(1e-6, t1 - t0)
            u = min(1, max(0, u))
            if kind == "hold":
                e = smoothstep(u) * 0.6 + u * 0.4
            elif kind == "out":
                e = smoothstep(u)
            elif kind == "cut":
                e = 1.0 if t >= t1 else 0.0
            else:
                e = smoother(u)
            P = {k2: lerp(A[k2], B[k2], e) for k2 in A}
            if kind == "fly" and t0 > 0.01:
                arc = math.sin(math.pi * e)
                P["D"] *= 1 + 0.28 * arc
                P["pitch"] -= 7 * arc
            return P, kind, e
    return keys[-1][3], "out", 1.0


# ------------------------------------------------------------------ phụ đề và màn hình nguồn
def subtitle_image(text, keywords, width, accent=(242, 184, 75), size=None):
    """Ảnh RGBA của một câu phụ đề (tối đa 2 dòng), từ khoá và con số nổi màu."""
    size = size or max(18, int(width * 0.034))
    f = props.font("sansb", size)
    dummy = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    maxw = width * 0.86
    # cân hai dòng cho đều, không để dòng sau chỉ còn một hai chữ
    full = dummy.textlength(text, font=f)
    if maxw < full <= maxw * 2:
        maxw = min(maxw, full / 2 + size * 1.6)
    words = text.split()
    lines, cur = [], []
    for wd in words:
        t = " ".join(cur + [wd])
        if dummy.textlength(t, font=f) <= maxw or not cur:
            cur.append(wd)
        else:
            lines.append(cur)
            cur = [wd]
    if cur:
        lines.append(cur)
    kw = {k.lower() for k in (keywords or []) if k}
    lh = int(size * 1.32)
    pad = int(size * 0.45)
    wmax = max(dummy.textlength(" ".join(ln), font=f) for ln in lines) if lines else 10
    W, H = int(wmax + pad * 2), int(lh * len(lines) + pad * 1.4)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, W - 1, H - 1], radius=int(size * 0.35), fill=(8, 8, 12, 170))
    y = pad * 0.7
    for ln in lines:
        lw = dummy.textlength(" ".join(ln), font=f)
        x = (W - lw) / 2
        for wd in ln:
            core = wd.strip(".,;:!?\"'()“”").lower()
            hot = core in kw or any(ch.isdigit() for ch in core)
            col = accent + (255,) if hot else (246, 244, 238, 255)
            d.text((x + 2, y + 2), wd, font=f, fill=(0, 0, 0, 160))
            d.text((x, y), wd, font=f, fill=col)
            x += dummy.textlength(wd + " ", font=f)
        y += lh
    return img


def split_for_subs(text, start, end, max_chars=88):
    """Câu dài chia thành vài đoạn phụ đề dài gần bằng nhau (ưu tiên ngắt sau dấu phẩy), thời gian chia theo
    số chữ. Không để đoạn cuối chỉ còn một hai chữ."""
    import math
    words = text.split()
    if not words:
        return []
    n = max(1, math.ceil(len(text) / max_chars))
    target = len(text) / n
    parts, cur = [], []
    for i, wd in enumerate(words):
        cur.append(wd)
        cur_len = len(" ".join(cur))
        left = len(words) - i - 1
        if len(parts) < n - 1 and left:
            nxt = len(" ".join(cur + [words[i + 1]]))
            comma = wd.endswith((",", ";", ":"))
            if (cur_len >= target * (0.7 if comma else 1.0)) or nxt > max_chars:
                parts.append(" ".join(cur))
                cur = []
    if cur:
        parts.append(" ".join(cur))
    total = sum(len(p) for p in parts) or 1
    out, t = [], start
    for p in parts:
        d = (end - start) * len(p) / total
        out.append((p, t, t + d))
        t += d
    return out


def credits_image(credits, width):
    """Ảnh dài cuộn ở cuối video: nguồn thông tin, nguồn ảnh, nguồn số liệu."""
    fs = max(14, int(width * 0.022))
    fh = props.font("sansb", int(fs * 1.5))
    fb = props.font("sans", fs)
    ft = props.font("sansb", int(fs * 2.1))
    dummy = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    rows = []
    if credits.get("title"):
        rows.append(("t", credits["title"]))
        rows.append(("gap", ""))
    for sec in credits.get("sections", []):
        if not sec.get("lines"):
            continue
        rows.append(("h", sec["head"]))
        for ln in sec["lines"]:
            for part in props.wrap(dummy, ln, fb, width * 0.8):
                rows.append(("b", part))
        rows.append(("gap", ""))
    if credits.get("footer"):
        rows.append(("b", credits["footer"]))
    hgt = {"t": int(fs * 3.0), "h": int(fs * 2.4), "b": int(fs * 1.5), "gap": int(fs * 1.6)}
    H = sum(hgt[k] for k, _ in rows) + 20
    img = Image.new("RGBA", (width, max(20, H)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    y = 0
    for k, txt in rows:
        if k == "t":
            d.text((width / 2, y + hgt[k] / 2), txt, font=ft, fill=(246, 240, 226, 255), anchor="mm")
        elif k == "h":
            d.text((width / 2, y + hgt[k] / 2), txt, font=fh, fill=(242, 184, 75, 255), anchor="mm")
        elif k == "b":
            d.text((width / 2, y + hgt[k] / 2), txt, font=fb, fill=(226, 224, 218, 255), anchor="mm")
        y += hgt[k]
    return img


# ------------------------------------------------------------------ bộ dựng
class Renderer:
    def __init__(self, plan: dict, ratio: str, scale: float = 1.0, cache_dir: str | None = None):
        self.plan = plan
        self.ratio = ratio
        W, H = (1920, 1080) if ratio == "16x9" else (1080, 1920)
        self.W, self.H = int(W * scale) // 2 * 2, int(H * scale) // 2 * 2
        self.fps = int(plan.get("fps", 30))
        self.tex = TexCache(cache_dir)
        self.voice_dur = float(plan["timeline"]["duration"])
        self.credits = plan.get("credits") or {}
        self.credits_dur = float(plan.get("credits_dur", 0.0) if self.credits.get("sections") else 0.0)
        self.duration = self.voice_dur + self.credits_dur
        self.groups, self.allp, self.ext = build_world(plan, self.tex)
        scenes = plan["scenes"]
        for i, g in enumerate(self.groups):
            tr = scenes[i].get("transition") or "fly"
            if i == 0:
                tr = "fly"
            if scenes[i].get("frame") == "photo" and tr == "fly":
                tr = "dip"
            if i > 0 and scenes[i - 1].get("frame") == "photo" and tr == "fly":
                tr = "dip"
            g["trans_in"] = tr
        self.vfov = VFOV_PORT if ratio == "9x16" else VFOV_LAND
        self.keys = plan_camera(self.groups, self.duration, ratio, self.vfov, self.W, self.H,
                                seed=int(plan.get("seed", 11)))
        x0, y0, x1, y1 = self.ext
        self.ppc = 5.0
        tkey = {"table": [round(x1 - x0), round(y1 - y0), self.ppc]}
        timg, _, _ = self.tex.get(tkey, "table", lambda: (Image.fromarray(
            props.table_texture(x1 - x0, y1 - y0, self.ppc)), x1 - x0, y1 - y0))
        tex = np.array(timg.convert("RGB"), np.uint8)
        self.table_lv = [tex]
        while min(self.table_lv[-1].shape[:2]) > 256:
            self.table_lv.append(cv2.pyrDown(self.table_lv[-1]))
        Wd, Hd = self.W, self.H
        yy, xx = np.mgrid[0:Hd, 0:Wd].astype(np.float32)
        r2 = ((xx - Wd / 2) / (Wd / 2)) ** 2 + ((yy - Hd / 2) / (Hd / 2)) ** 2
        self.vig_m = (np.clip(r2 / 2, 0, 1) ** 1.3)[..., None].astype(np.float32)
        gr = np.random.default_rng(3)
        self.grain = [gr.normal(0, 1, (Hd // 2, Wd // 2)).astype(np.float32) for _ in range(6)]
        self.qs = 4
        qh, qw = Hd // self.qs, Wd // self.qs
        gy, gx = np.mgrid[0:qh, 0:qw].astype(np.float64)
        self.qpix = np.stack([(gx + 0.5) * self.qs, (gy + 0.5) * self.qs, np.ones_like(gx)], -1)
        dr = np.random.default_rng(5)
        n = 400
        self.dust = np.c_[dr.uniform(x0, x1, n), dr.uniform(y0, y1, n), dr.uniform(2, 40, n)]
        self.dust_ph = dr.uniform(0, 6.28, (n, 3))
        self.lv_cache: OrderedDict = OrderedDict()
        self.dyn_cache: OrderedDict = OrderedDict()
        self._sub_cache: OrderedDict = OrderedDict()
        self._photo_cache: dict = {}
        brand = plan.get("brand") or {}
        self.accent = tuple(int(brand.get("lamp", "#f2b84b").lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
        self.logo = None
        if brand.get("logo") and os.path.exists(brand["logo"]):
            try:
                lg = Image.open(brand["logo"]).convert("RGBA")
                lw = int(self.W * (0.09 if ratio == "16x9" else 0.14))
                lg = lg.resize((lw, max(1, int(lg.height * lw / lg.width))), Image.LANCZOS)
                a = np.array(lg, np.float32)
                a[..., 3] *= 0.75
                self.logo = a
                self.logo_pos = brand.get("logo_pos", "tr")
            except Exception:  # noqa: BLE001
                self.logo = None
        self.subs = []
        if plan.get("subtitles", True):
            for s in plan["timeline"]["sentences"]:
                for txt, a, b in split_for_subs(s.get("text", ""), s["start"], s["end"],
                                                84 if ratio == "16x9" else 44):
                    self.subs.append((a, b, txt, s.get("keywords") or []))
        self._setup_events()
        self._credit_img = None

    # ---------------------------------------------------------- mốc sự kiện
    def _setup_events(self):
        self.hits = []
        self.type_times = {}
        typed = []
        for g in self.groups:
            sc = g["scene"]
            if sc.get("hit") and g["sents"]:
                k = min(int(sc.get("hit_sentence", 0) or 0), len(g["sents"]) - 1)
                th = g["sents"][k]["end"] - 0.25
                self.hits.append(th)
                for p in g["items"]:
                    if p.alt_loader is not None:
                        p.alt_from = th
            elif sc.get("hit"):
                self.hits.append(g["start"] + 1.0)
            for p in g["items"]:
                if p.dynamic and p.dynamic[0] == "typewriter":
                    text = p.dynamic[1].get("text", "")
                    t0 = (g["start"] or 0) + (0.5 if g["i"] else 0.6)
                    t1 = max(t0 + 1.0, (g["end"] or t0 + 2) - 0.4)
                    ts = typing_schedule(len(text), t0, t1, seed=len(text) + g["i"]) if text else np.array([])
                    self.type_times[p.name] = ts
                    typed.append((ts.tolist(), text))
        self.typed = typed
        self.trans = []
        for i, g in enumerate(self.groups):
            if i and g["trans_in"] != "fly":
                self.trans.append((g["start"], g["trans_in"]))

    def audio_plan(self) -> dict:
        """Mốc cho nhạc và tiếng động (giống plan.json của skill)."""
        type_chars, typed_text = [], ""
        for ts, text in self.typed:
            type_chars += ts
            typed_text += text
        return {"duration": self.duration, "voice_duration": self.voice_dur, "fps": self.fps, "hits": self.hits,
                "type_chars": type_chars, "typed_text": typed_text,
                "scene_starts": [g["start"] for g in self.groups], "end_scene": self.groups[-1]["end"],
                "transitions": [[k[0], k[1]] for k in self.keys if k[4] == "fly"],
                "cuts": [[t, kind] for t, kind in self.trans],
                "scene_sfx": [g["scene"].get("sfx") or [] for g in self.groups],
                "scene_styles": [g["style"] for g in self.groups]}

    # ---------------------------------------------------------- tông màu theo thời gian
    def tone_at(self, t):
        names = [g["scene"].get("tone") or self.plan.get("tone") or "night_lamp" for g in self.groups]
        idx = 0
        for i, g in enumerate(self.groups):
            if t >= (g["start"] or 0) - TONE_XFADE / 2:
                idx = i
        cur = TONES.get(names[idx], TONES["night_lamp"])
        if idx > 0:
            s = self.groups[idx]["start"]
            u = (t - (s - TONE_XFADE / 2)) / TONE_XFADE
            if u < 1:
                prev = TONES.get(names[idx - 1], TONES["night_lamp"])
                return mix_tone(prev, cur, smoothstep(u))
        return cur

    # ---------------------------------------------------------- một khung hình
    def frame(self, t):
        if t >= self.voice_dur and self.credits_dur > 0:
            return self.credits_frame(t)
        g = self.group_at(t)
        if g is not None and g["scene"].get("frame") == "photo" and self.photo_for(g) is not None \
                and (g["start"] or 0) <= t:
            img = self.photo_frame(g, t)
            img = self.grade(img, self.tone_at(t), t)
        else:
            img = self.frame3d(t)
        img = self.transitions(img, t)
        img = self.overlays(img, t)
        return img

    def group_at(self, t):
        cur = None
        for g in self.groups:
            if (g["start"] or 0) <= t + 1e-6:
                cur = g
        return cur

    def frame3d(self, t, keys=None):
        P, kind, e = pose_at(keys or self.keys, t)
        shake = 0.0
        zoom = 1.0
        for th in self.hits:
            if 0 <= t - th < 0.6:
                shake = max(shake, (1 - (t - th) / 0.6) ** 2)
            g = self.group_at(th)
            if g is not None and g.get("cam_kind") == "punch" and 0 <= t - th + 0.12 < 1.2:
                u = (t - th + 0.12)
                zoom = min(zoom, 1 - 0.16 * (smoothstep(u / 0.12) if u < 0.12 else max(0, 1 - (u - 0.12) / 1.0)))
        if shake or zoom != 1.0:
            P = dict(P)
            P["D"] *= zoom
            P["x"] += math.sin(t * 91) * 0.35 * shake
            P["y"] += math.cos(t * 77) * 0.35 * shake
            P["roll"] += math.sin(t * 60) * 0.6 * shake
        cam = Cam((P["x"], P["y"]), P["D"], P["yaw"], P["pitch"], P["roll"], self.W, self.H, self.vfov)
        tone = self.tone_at(t)
        img = self.draw_table(cam)
        self._emit = None
        for p in self.allp:
            self.draw_prop(img, p, cam, t)
        img = self.lighting(img, cam, P, t, tone)
        img = self.post3d(img, cam, t)
        return self.grade(img, tone, t)

    def draw_table(self, cam):
        x0, y0, x1, y1 = self.ext
        ppc = self.ppc
        S = np.array([[1 / ppc, 0, x0], [0, -1 / ppc, y1], [0, 0, 1.0]])
        Mt = cam.M @ S
        c = np.array([cam.W / 2, cam.H / 2, 1.0])
        q = np.linalg.inv(Mt) @ c
        q /= q[2]
        p1 = Mt @ (q + [1, 0, 0])
        p0 = Mt @ q
        scr = np.linalg.norm(p1[:2] / p1[2] - p0[:2] / p0[2])
        lvl = int(np.clip(math.floor(math.log2(max(1e-6, 1 / max(scr, 1e-6)))), 0, len(self.table_lv) - 1))
        f = 2 ** lvl
        J = Mt @ np.diag([f, f, 1.0])
        out = cv2.warpPerspective(self.table_lv[lvl], J, (cam.W, cam.H), flags=cv2.INTER_LINEAR,
                                  borderMode=cv2.BORDER_CONSTANT, borderValue=(14, 12, 12))
        return out.astype(np.float32)

    def levels(self, p, t):
        if p.dynamic:
            st = self.dyn_state(p, t)
            if st is not None:
                key = (p.name, st)
                lv = self.dyn_cache.get(key)
                if lv is None:
                    kind, spec, seed, gi = p.dynamic
                    kw = dict(st) if isinstance(st, tuple) and st and isinstance(st[0], tuple) else {}
                    img, _, _ = self.tex.get(spec, seed, lambda: props.build(spec, seed, **kw), **kw)
                    lv = pyramid(img)
                    self.dyn_cache[key] = lv
                    while len(self.dyn_cache) > 24:
                        self.dyn_cache.popitem(last=False)
                return lv
        use_alt = p.alt_loader is not None and t >= p.alt_from
        key = (p.name, use_alt)
        lv = self.lv_cache.get(key)
        if lv is None:
            lv = pyramid((p.alt_loader if use_alt else p.loader)())
            self.lv_cache[key] = lv
            while len(self.lv_cache) > 48:
                self.lv_cache.popitem(last=False)
        else:
            self.lv_cache.move_to_end(key)
        return lv

    def dyn_state(self, p, t):
        kind, spec, seed, gi = p.dynamic
        g = self.groups[gi]
        if kind == "typewriter":
            ts = self.type_times.get(p.name)
            if ts is None or not len(ts):
                return None
            n = int(np.searchsorted(ts, t, side="right"))
            return (("nchars", n),)
        a, b = g["start"] or 0, g["end"] or 1
        if kind == "table":
            hl = spec.get("highlights")
            if not hl:
                return (("highlight", -1),)
            k = 0
            for j, s in enumerate(g["sents"]):
                if t >= s["start"]:
                    k = j
            row = hl[k] if k < len(hl) else -1
            return (("highlight", int(row) if row is not None else -1),)
        span = max(1.5, (b - a) * 0.6)
        u = float(np.clip((t - a - 0.4) / span, 0, 1))
        q = round(u * 16) / 16
        return (("progress", q),)

    def draw_prop(self, img, p, cam, t):
        pc, z = cam.project(p.corners)
        if (z < 3).any():
            return
        W, H = cam.W, cam.H
        bx0, by0 = np.floor(pc.min(0)).astype(int) - 40
        bx1, by1 = np.ceil(pc.max(0)).astype(int) + 40
        if bx1 < 0 or by1 < 0 or bx0 > W or by0 > H:
            return
        cx0, cy0, cx1, cy1 = max(0, bx0), max(0, by0), min(W, bx1), min(H, by1)
        if cx1 - cx0 < 2 or cy1 - cy0 < 2:
            return
        px_per_cm = np.linalg.norm(pc[1] - pc[0]) / p.w
        off = np.array([0.55, -0.75, 0.0]) * (0.6 + p.z)
        sc, _ = cam.project(p.corners - [0, 0, p.z] + off)
        mask = np.zeros((cy1 - cy0, cx1 - cx0), np.float32)
        cv2.fillConvexPoly(mask, np.round((sc - [cx0, cy0]) * 4).astype(np.int32), 1.0, cv2.LINE_AA, shift=2)
        k = max(1.0, px_per_cm * (0.35 + 0.5 * p.z))
        mask = cv2.GaussianBlur(mask, (0, 0), k)
        reg = img[cy0:cy1, cx0:cx1]
        reg *= (1 - 0.62 * mask)[..., None]
        lv = self.levels(p, t)
        tex_w = lv[0].shape[1]
        scr_w = max(1.0, np.linalg.norm(pc[1] - pc[0]))
        lvl = int(np.clip(math.floor(math.log2(max(1.0, tex_w / scr_w))), 0, len(lv) - 1))
        tex = lv[lvl]
        th, tw = tex.shape[:2]
        src = np.float32([[0, 0], [tw, 0], [tw, th], [0, th]])
        dst = np.float32(pc - [cx0, cy0])
        Hm = cv2.getPerspectiveTransform(src, dst)
        war = cv2.warpPerspective(tex, Hm, (cx1 - cx0, cy1 - cy0), flags=cv2.INTER_LINEAR,
                                  borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0)).astype(np.float32)
        a = war[..., 3:4] / 255.0
        reg *= (1 - a)
        reg += war[..., :3]
        if self._emit is not None:
            self._emit[0][cy0:cy1, cx0:cx1] *= (1 - a)
        if p.emissive:
            if self._emit is None:
                self._emit = (np.zeros((H, W, 1), np.float32), np.zeros((H, W, 3), np.float32))
            ea, ec = self._emit
            ea[cy0:cy1, cx0:cx1] = ea[cy0:cy1, cx0:cx1] * (1 - a) + a
            ec[cy0:cy1, cx0:cx1] = ec[cy0:cy1, cx0:cx1] * (1 - a) + war[..., :3]

    def plane_q(self, cam):
        q = self.qpix @ cam.Minv.T
        X, Y = q[..., 0] / q[..., 2], q[..., 1] / q[..., 2]
        P = np.stack([X, Y, np.zeros_like(X)], -1)
        depth = (P - cam.C) @ cam.R[2]
        return X, Y, depth

    def lighting(self, img, cam, P, t, tone):
        X, Y, depth = self.plane_q(cam)
        self._depth = depth
        L = np.array([P["x"] + LAMP_OFFSET[0], P["y"] + LAMP_OFFSET[1]])
        r2 = (X - L[0]) ** 2 + (Y - L[1]) ** 2
        flick = 1 + 0.018 * math.sin(t * 7.3) + 0.01 * math.sin(t * 17.1)
        for th in self.hits:
            if 0 <= t - th < 0.35:
                flick += 0.35 * (1 - (t - th) / 0.35)
        spot = np.exp(-r2 / (2 * LAMP_SIGMA ** 2)) * flick
        fill = np.exp(-r2 / (2 * FILL_SIGMA ** 2)) * FILL_GAIN
        amb = np.array(tone["ambient"], np.float32) * tone["ambient_gain"]
        lamp = np.array(tone["lamp"], np.float32)
        lt = amb[None, None] + (spot + fill)[..., None].astype(np.float32) * lamp[None, None]
        lt = cv2.resize(lt.astype(np.float32), (cam.W, cam.H), interpolation=cv2.INTER_LINEAR)
        self._light = lt
        out = img / 255.0 * lt
        if self._emit is not None:
            ea, ec = self._emit
            out = out * (1 - ea) + (ec / 255.0) * ea * 0.95
        return out

    def post3d(self, img, cam, t):
        W, H = cam.W, cam.H
        depth = self._depth
        coc = np.abs(1.0 / np.maximum(depth, 1) - 1.0 / cam.focus) * cam.focus * 1.9
        wgt = np.clip(coc - 0.06, 0, 1).astype(np.float32)
        wgt = cv2.resize(wgt, (W, H), interpolation=cv2.INTER_LINEAR)[..., None]
        small = cv2.resize(img, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
        bl = cv2.GaussianBlur(small, (0, 0), 2.2)
        blur = cv2.resize(bl, (W, H), interpolation=cv2.INTER_LINEAR)
        img = img * (1 - wgt) + blur * wgt
        self.draw_dust(img, cam, t)
        return img

    def grade(self, img, tone, t):
        """Chỉnh màu theo tông: bloom, nâng vùng tối, pha màu đêm, độ bão hoà, đen trắng, sepia, tối góc, hạt phim."""
        W, H = self.W, self.H
        br = np.maximum(cv2.resize(img, (W // 8, H // 8), interpolation=cv2.INTER_AREA) - 0.62, 0)
        br = cv2.GaussianBlur(br, (0, 0), 4)
        img = img + 0.35 * cv2.resize(br, (W, H), interpolation=cv2.INTER_LINEAR)
        lift = np.array(tone["lift"], np.float32)
        img = img + lift * (1 - np.clip(img.mean(2, keepdims=True) * 3, 0, 1))
        lum = img.mean(2, keepdims=True)
        s = np.clip(1 - lum * 1.6, 0, 1) ** 2 * 0.55
        img = img * (1 - s) + lum * np.array(tone["night"], np.float32) * 1.25 * s
        img = img / (1 + 0.28 * img)
        img = img * 1.2
        sat = tone.get("sat", 1.0)
        if sat != 1.0 or tone.get("mono", 0) or tone.get("sepia", 0):
            lum = img.mean(2, keepdims=True)
            img = lum + (img - lum) * sat
            if tone.get("sepia", 0):
                sep = lum * np.array([1.12, 0.96, 0.74], np.float32)
                img = img * (1 - tone["sepia"]) + sep * tone["sepia"]
        c = tone.get("contrast", 1.0)
        if c != 1.0:
            img = (img - 0.42) * c + 0.42
        img *= (1 - tone.get("vignette", 0.55) * self.vig_m)
        gr = self.grain[int(t * self.fps) % len(self.grain)]
        gr = cv2.resize(gr, (W, H), interpolation=cv2.INTER_NEAREST)[..., None]
        img = img + gr * tone.get("grain", 0.035) * (0.4 + 0.6 * np.sqrt(np.clip(img, 0, 1)))
        fade = min(1.0, t / 0.8)
        if self.credits_dur <= 0:
            fade *= min(1.0, max(0.0, (self.duration - t) / 1.8))
        img *= fade
        return np.clip(img, 0, 1)

    def draw_dust(self, img, cam, t):
        D = self.dust.copy()
        D[:, 0] += np.sin(t * 0.21 + self.dust_ph[:, 0]) * 3
        D[:, 1] += np.sin(t * 0.17 + self.dust_ph[:, 1]) * 3
        D[:, 2] += np.sin(t * 0.13 + self.dust_ph[:, 2]) * 2
        pc, z = cam.project(D)
        ok = (z > 5) & (pc[:, 0] > 0) & (pc[:, 0] < cam.W) & (pc[:, 1] > 0) & (pc[:, 1] < cam.H)
        lt = self._light
        for (x, y), zz in zip(pc[ok], z[ok]):
            xi, yi = int(x), int(y)
            b = float(lt[yi, xi].mean()) - 0.25
            if b <= 0.02:
                continue
            r = max(1, int(cam.F * 0.06 / zz))
            col = (0.9 * b * 0.5, 0.8 * b * 0.5, 0.6 * b * 0.5)
            cv2.circle(img, (xi, yi), r, col, -1, cv2.LINE_AA)

    # ---------------------------------------------------------- ảnh lớn chuyển động chậm
    def photo_for(self, g):
        sc = g["scene"]
        pth = sc.get("image") or (sc.get("main") or {}).get("image")
        if not pth or not os.path.exists(pth):
            return None
        if pth not in self._photo_cache:
            try:
                im = Image.open(pth).convert("RGB")
                sc_ = max(self.W * 1.25 / im.width, self.H * 1.25 / im.height)
                big = im.resize((max(1, int(im.width * sc_)), max(1, int(im.height * sc_))), Image.LANCZOS)
                fit = min(self.W / im.width, self.H / im.height)
                fg = im.resize((max(1, int(im.width * fit)), max(1, int(im.height * fit))), Image.LANCZOS)
                bg = big.filter(ImageFilter.GaussianBlur(28))
                self._photo_cache[pth] = (np.array(bg, np.float32) / 255 * 0.55, np.array(fg, np.float32) / 255)
            except Exception:  # noqa: BLE001
                self._photo_cache[pth] = None
        return self._photo_cache[pth]

    def photo_frame(self, g, t):
        bg, fg = self.photo_for(g)
        a, b = g["start"] or 0, g["end"] or 1
        u = float(np.clip((t - a) / max(0.5, b - a + 1.0), 0, 1))
        W, H = self.W, self.H
        z = 1.0 + 0.12 * u
        out = np.zeros((H, W, 3), np.float32)
        bh, bw = bg.shape[:2]
        x0, y0 = (bw - W) // 2, (bh - H) // 2
        out[:] = bg[y0:y0 + H, x0:x0 + W]
        fh, fw = fg.shape[:2]
        sw, sh = int(fw * z), int(fh * z)
        big = cv2.resize(fg, (sw, sh), interpolation=cv2.INTER_LINEAR)
        focus = g["scene"].get("focus") or [0.5, 0.45]
        cx = (sw - W) * float(focus[0]) * u + (sw - W) / 2 * (1 - u) if sw > W else (sw - W) / 2
        cy = (sh - H) * float(focus[1]) * u + (sh - H) / 2 * (1 - u) if sh > H else (sh - H) / 2
        sx, sy = int(round(cx)), int(round(cy))
        dx0, dy0 = max(0, -sx), max(0, -sy)
        sx0, sy0 = max(0, sx), max(0, sy)
        cw, ch = min(W - dx0, sw - sx0), min(H - dy0, sh - sy0)
        out[dy0:dy0 + ch, dx0:dx0 + cw] = big[sy0:sy0 + ch, sx0:sx0 + cw]
        # khoanh đỏ vào chi tiết
        if g["scene"].get("circle") and u > 0.35:
            fx, fy = g["scene"]["circle"][:2]
            px = int(dx0 - sx0 + float(fx) * sw)
            py = int(dy0 - sy0 + float(fy) * sh)
            k = min(1.0, (u - 0.35) / 0.2)
            r = int(min(W, H) * 0.12)
            cv2.ellipse(out, (px, py), (r, int(r * 0.8)), -8, 0, 360 * k, (0.85, 0.12, 0.12),
                        max(3, W // 300), cv2.LINE_AA)
        # gạch chân chi tiết (dòng chữ trong ảnh văn bản, tên trên biển)
        if g["scene"].get("underline") and u > 0.35:
            ul = g["scene"]["underline"]
            fx, fy = float(ul[0]), float(ul[1])
            fw = float(ul[2]) if len(ul) > 2 else 0.3
            k = min(1.0, (u - 0.35) / 0.25)
            x0 = int(dx0 - sx0 + (fx - fw / 2) * sw)
            x1 = int(x0 + fw * sw * k)
            py = int(dy0 - sy0 + fy * sh)
            th = max(4, W // 240)
            for dy, a in ((0, 1.0), (th, 0.55)):        # nét bút dạ hai lớp cho giống gạch tay
                cv2.line(out, (x0, py + dy), (x1, py + dy - int(th * 0.4)), (0.85 * a, 0.12 * a, 0.12 * a), th,
                         cv2.LINE_AA)
        return out

    # ---------------------------------------------------------- chuyển cảnh, phụ đề, viền, logo
    def transitions(self, img, t):
        for tb, kind in self.trans:
            dt = t - tb
            if kind == "flash" and -0.12 < dt < 0.45:
                k = (dt + 0.12) / 0.12 if dt < 0 else max(0.0, 1 - dt / 0.45)
                img = img + (1 - img) * (0.9 * k)
            elif kind == "dip" and -0.4 < dt < 0.4:
                img = img * (abs(dt) / 0.4) ** 1.5
            elif kind == "flip" and -0.35 < dt < 0.35:
                img = flip_warp(img, dt / 0.35)
        return img

    def overlays(self, img, t):
        W, H = self.W, self.H
        out = (np.clip(img, 0, 1) * 255).astype(np.uint8)
        # viền đen cho cảnh kịch tính
        g = self.group_at(t)
        if g is not None and (g["scene"].get("hit") or g["scene"].get("tone") == "red_alert"
                              or g["scene"].get("letterbox")):
            a, b = g["start"] or 0, g["end"] or 0
            k = min(smoothstep((t - a) / 0.6), smoothstep((b + 0.6 - t) / 0.6))
            bar = int((H if self.ratio == "16x9" else W) * 0.075 * k)
            if bar > 0:
                if self.ratio == "16x9":
                    out[:bar] = 0
                    out[H - bar:] = 0
                else:
                    out[:int(bar * 1.4)] = 0
                    out[H - int(bar * 1.4):] = 0
        # phụ đề
        if self.subs and t < self.voice_dur:
            for a, b, txt, kw in self.subs:
                if a - 0.05 <= t < b + 0.05:
                    k = min(1.0, (t - a + 0.05) / 0.15, (b + 0.05 - t) / 0.15)
                    simg = self._sub_cache.get(txt)
                    if simg is None:
                        simg = np.array(subtitle_image(txt, kw, W, self.accent,
                                                       None if self.ratio == "16x9" else max(22, int(W * 0.05))),
                                        np.float32)
                        self._sub_cache[txt] = simg
                        while len(self._sub_cache) > 12:
                            self._sub_cache.popitem(last=False)
                    yb = int(H * (0.9 if self.ratio == "16x9" else 0.8))
                    blend(out, simg, (W - simg.shape[1]) // 2, yb - simg.shape[0], k)
                    break
        # logo kênh
        if self.logo is not None and t < self.voice_dur:
            lh, lw = self.logo.shape[:2]
            m = int(W * 0.025)
            pos = getattr(self, "logo_pos", "tr")
            x = W - lw - m if "r" in pos else m
            y = m if "t" in pos else H - lh - m
            blend(out, self.logo, x, y, min(1.0, t / 1.0))
        return out

    # ---------------------------------------------------------- màn hình nguồn cuối video
    def credits_frame(self, t):
        base = self.frame3d(min(t, self.duration - 0.01))
        if self._credit_img is None:
            self._credit_img = np.array(credits_image(self.credits, self.W), np.float32)
        u = (t - self.voice_dur) / max(0.1, self.credits_dur)
        dim = min(1.0, (t - self.voice_dur) / 0.8)
        img = (base * (1 - 0.82 * dim) * 255).astype(np.uint8)
        ci = self._credit_img
        ch = ci.shape[0]
        travel = ch + self.H * 0.6
        y = int(self.H * 0.85 - travel * u) if ch > self.H * 0.7 else int((self.H - ch) / 2)
        blend(img, ci, 0, y, min(1.0, dim, max(0.0, (self.duration - t) / 0.8)))
        return img


def blend(out, rgba, x, y, k=1.0):
    """Dán ảnh RGBA (float 0..255) lên khung uint8 tại (x, y), cắt phần tràn ra ngoài."""
    H, W = out.shape[:2]
    h, w = rgba.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0 or k <= 0:
        return
    src = rgba[y0 - y:y1 - y, x0 - x:x1 - x]
    a = src[..., 3:4] / 255.0 * k
    reg = out[y0:y1, x0:x1].astype(np.float32)
    out[y0:y1, x0:x1] = (reg * (1 - a) + src[..., :3] * a).astype(np.uint8)


def flip_warp(img, u):
    """Lật trang: u -1..0 trang cũ gập sang trái, 0..1 trang mới mở ra từ phải."""
    H, W = img.shape[:2]
    out = np.zeros_like(img)
    if u < 0:
        k = 1 + u           # 1 -> 0
        x1 = W * k
        src = np.float32([[0, 0], [W, 0], [W, H], [0, H]])
        dst = np.float32([[0, 0], [x1, H * 0.04 * (1 - k)], [x1, H - H * 0.04 * (1 - k)], [0, H]])
    else:
        k = u               # 0 -> 1
        x0 = W * (1 - k)
        src = np.float32([[0, 0], [W, 0], [W, H], [0, H]])
        dst = np.float32([[x0, H * 0.04 * (1 - k)], [W, 0], [W, H], [x0, H - H * 0.04 * (1 - k)]])
    M = cv2.getPerspectiveTransform(src, dst)
    war = cv2.warpPerspective(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    shade = 0.55 + 0.45 * (abs(u) if u > 0 else (1 + u))
    out = war * shade
    return out


def mix_tone(a, b, u):
    out = {}
    for k, v in b.items():
        if isinstance(v, tuple):
            out[k] = tuple(lerp(x, y, u) for x, y in zip(a.get(k, v), v))
        elif isinstance(v, (int, float)):
            out[k] = lerp(a.get(k, v), v, u)
        else:
            out[k] = v
    return out


def typing_schedule(n, t0, t1, seed=9):
    if n <= 0:
        return np.array([])
    rng = np.random.default_rng(seed)
    gaps = rng.uniform(0.6, 1.4, n)
    ts = np.cumsum(gaps)
    ts = t0 + (ts - ts[0]) / max(1e-6, ts[-1] - ts[0]) * (t1 - t0) if n > 1 else np.array([t0])
    return ts
