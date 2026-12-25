"""Tư liệu của Video thuyết minh: kéo cả thư mục ảnh và video vào, mỗi tệp có mã băm nội dung.

Bước chạy trên máy, không tốn lượt AI: xoay theo EXIF, ảnh nhỏ 512 điểm, đo độ nét và độ sáng, lọc trùng và gần
trùng, cắt video thành từng cảnh quay rồi lấy khung giữa. Tên thư mục con là gợi ý nội dung, được giữ lại.
Mô tả của AI lưu theo mã băm để dùng lại cho video sau mà không phải hỏi lại."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess

import cv2
import numpy as np
from PIL import Image, ImageOps

IMG_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".heic"}
VID_EXT = {".mp4", ".mov", ".mkv", ".avi", ".m4v", ".webm", ".mts", ".3gp"}


def kind_of(path: str) -> str:
    e = os.path.splitext(path)[1].lower()
    return "image" if e in IMG_EXT else ("video" if e in VID_EXT else "")


def file_hash(path: str) -> str:
    h = hashlib.sha1()
    sz = os.path.getsize(path)
    h.update(str(sz).encode())
    with open(path, "rb") as f:
        h.update(f.read(2 * 1024 * 1024))
        if sz > 3 * 1024 * 1024:
            f.seek(-1024 * 1024, 2)
            h.update(f.read())
    return h.hexdigest()[:16]


def scan(paths: list[str]) -> list[tuple[str, str]]:
    """Mọi ảnh, video trong các tệp/thư mục đưa vào: [(đường dẫn, gợi ý thư mục)]."""
    out = []
    for p in paths:
        if os.path.isdir(p):
            base = os.path.dirname(os.path.abspath(p))
            for root, dirs, files in os.walk(p):
                dirs.sort()
                for f in sorted(files):
                    fp = os.path.join(root, f)
                    if kind_of(fp):
                        rel = os.path.relpath(root, base)
                        out.append((fp, rel.replace("\\", "/")))
        elif os.path.isfile(p) and kind_of(p):
            out.append((p, os.path.basename(os.path.dirname(p))))
    return out


def dhash(gray: np.ndarray) -> int:
    s = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA)
    bits = (s[:, 1:] > s[:, :-1]).flatten()
    return int("".join("1" if b else "0" for b in bits), 2)


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def analyze_image(path: str, thumb: str) -> dict:
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    w, h = im.size
    t = im.copy()
    t.thumbnail((512, 512), Image.LANCZOS)
    t.save(thumb, quality=86)
    a = np.asarray(t)
    g = cv2.cvtColor(a, cv2.COLOR_RGB2GRAY)
    return {"w": w, "h": h, "sharp": round(float(cv2.Laplacian(g, cv2.CV_64F).var()), 1),
            "bright": round(float(g.mean()), 1), "dhash": dhash(g)}


def probe(ffprobe: str, path: str) -> dict:
    r = subprocess.run([ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height:format=duration", "-of", "json", path], capture_output=True, text=True,
                       **_nowin())
    try:
        d = json.loads(r.stdout or "{}")
        st = (d.get("streams") or [{}])[0]
        return {"w": int(st.get("width") or 0), "h": int(st.get("height") or 0),
                "dur": float((d.get("format") or {}).get("duration") or 0)}
    except (ValueError, TypeError):
        return {"w": 0, "h": 0, "dur": 0.0}


def _nowin():
    from ..render.video import popen_kwargs
    return popen_kwargs()


def shots_of(ffmpeg: str, path: str, dur: float, fps: float = 4.0, thr: float = 28.0, min_len: float = 1.5):
    """Cắt video thành từng cảnh quay theo độ khác nhau giữa các khung (ảnh nhỏ 160 điểm)."""
    W, H = 160, 90
    p = subprocess.run([ffmpeg, "-v", "error", "-i", path, "-vf", f"fps={fps},scale={W}:{H}", "-f", "rawvideo",
                        "-pix_fmt", "gray", "-"], capture_output=True, **_nowin())
    a = np.frombuffer(p.stdout, np.uint8)
    n = len(a) // (W * H)
    if n < 2:
        return [(0.0, max(0.5, dur))]
    fr = a[:n * W * H].reshape(n, H, W).astype(np.int16)
    diff = np.abs(fr[1:] - fr[:-1]).mean((1, 2))
    cuts = [0.0]
    for i, d in enumerate(diff):
        t = (i + 1) / fps
        if d > thr and t - cuts[-1] >= min_len:
            cuts.append(t)
    end = dur or n / fps
    out = []
    for i, c in enumerate(cuts):
        b = cuts[i + 1] if i + 1 < len(cuts) else end
        if b - c >= 0.8:
            out.append((round(c, 2), round(b, 2)))
    return out or [(0.0, end)]


def grab(ffmpeg: str, path: str, t: float, out: str) -> bool:
    r = subprocess.run([ffmpeg, "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", path, "-frames:v", "1", "-vf",
                        "scale='min(512,iw)':-2", out], capture_output=True, **_nowin())
    return r.returncode == 0 and os.path.exists(out)


def desc_cache_path() -> str:
    from .. import paths
    return os.path.join(paths.data_root(), "media_desc.json")


def load_desc_cache() -> dict:
    try:
        return json.load(open(desc_cache_path(), encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_desc_cache(d: dict) -> None:
    p = desc_cache_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, p)


def add(project, paths_: list[str], progress=None, cancelled=None) -> dict:
    """Thêm tư liệu vào dự án. Trả {added, skipped, dups}."""
    from ..render.video import ffmpeg_bin
    ff = ffmpeg_bin()
    fp_ = os.path.join(os.path.dirname(ff), "ffprobe" + (".exe" if ff.lower().endswith(".exe") else ""))
    if not os.path.exists(fp_):
        fp_ = "ffprobe"
    med = project.data.setdefault("media", {})
    items = med.setdefault("items", {})
    order = med.setdefault("order", [])
    tdir = project.sub("cache", "thumbs")
    cache = load_desc_cache()
    files = scan(paths_)
    added = skipped = dups = 0
    for k, (path, hint) in enumerate(files):
        if cancelled and cancelled():
            break
        if progress:
            progress(k / max(1, len(files)), f"Xem tư liệu {k + 1}/{len(files)}")
        try:
            h = file_hash(path)
        except OSError:
            continue
        kind = kind_of(path)
        if kind == "image":
            if h in items:
                skipped += 1
                continue
            thumb = os.path.join(tdir, h + ".jpg")
            try:
                info = analyze_image(path, thumb)
            except Exception:  # noqa: BLE001
                continue
            it = {"id": h, "type": "image", "path": path, "folder": hint, "name": os.path.basename(path),
                  "thumb": thumb, **info}
            for o in items.values():
                if o.get("type") == "image" and o.get("dhash") is not None and not o.get("dup_of") and \
                        hamming(int(o["dhash"]), int(info["dhash"])) <= 5:
                    it["dup_of"] = o["id"]
                    dups += 1
                    break
            if h in cache:
                it["desc"] = cache[h]
            items[h] = it
            order.append(h)
            added += 1
        else:
            if any(i.get("parent") == h for i in items.values()):
                skipped += 1
                continue
            pr = probe(fp_, path)
            for j, (a, b) in enumerate(shots_of(ff, path, pr["dur"])):
                sid = f"{h}-{j}"
                thumb = os.path.join(tdir, sid + ".jpg")
                grab(ff, path, (a + b) / 2, thumb)
                g = cv2.imread(thumb, cv2.IMREAD_GRAYSCALE) if os.path.exists(thumb) else None
                it = {"id": sid, "type": "video", "path": path, "parent": h, "folder": hint,
                      "name": f"{os.path.basename(path)} ({a:.0f}-{b:.0f} giây)", "thumb": thumb, "in": a,
                      "dur": round(b - a, 2), "w": pr["w"], "h": pr["h"],
                      "sharp": round(float(cv2.Laplacian(g, cv2.CV_64F).var()), 1) if g is not None else 0,
                      "bright": round(float(g.mean()), 1) if g is not None else 0}
                if sid in cache:
                    it["desc"] = cache[sid]
                items[sid] = it
                order.append(sid)
                added += 1
    project.save()
    return {"added": added, "skipped": skipped, "dups": dups}


def usable(project) -> list[dict]:
    """Tư liệu dùng được để ghép: bỏ ảnh trùng và ảnh anh đã gạt bỏ."""
    med = project.data.get("media") or {}
    items = med.get("items") or {}
    return [items[i] for i in med.get("order") or [] if i in items and not items[i].get("dup_of")
            and not items[i].get("off")]
