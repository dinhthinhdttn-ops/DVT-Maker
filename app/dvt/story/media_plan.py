"""Kế hoạch dựng của Video thuyết minh: gộp cảnh, tư liệu (đường dẫn, bản xem trước video), mẫu giao diện,
bìa, logo, phụ đề vào plan.json để các tiến trình con dựng mà không cần mở dự án."""
from __future__ import annotations

import copy
import os

from . import kinds as K


def media_render_plan(project, cfg: dict, timeline: dict | None = None, brand: dict | None = None) -> dict:
    from ..render.media.renderer import VERSION
    from ..render.media.themes import get as get_theme, merge
    d = project.data
    tl = copy.deepcopy(timeline or d["voice"]["timeline"])
    sents = project.sentences()
    by_id = {s["id"]: s for s in sents}
    for k, s in enumerate(tl["sentences"]):
        src = by_id.get(s.get("id")) or (sents[k] if k < len(sents) else None)
        if src:
            s["text"] = src["display"]
            s["keywords"] = src["keywords"]
    items = (d.get("media") or {}).get("items") or {}
    proxies = (d.get("media") or {}).get("proxies") or {}
    scenes = []
    for i, sc in enumerate(project.scenes):
        x = copy.deepcopy(sc)
        x.pop("alts", None)
        shots = []
        for sh in x.get("shots") or []:
            it = items.get(str(sh.get("src")))
            if not it or not it.get("path"):
                continue
            sh = dict(sh, path=it["path"], type=it["type"])
            if it["type"] == "video":
                pk = proxy_key(sh)
                p = proxies.get(pk) or {}
                sh.update({"proxy": p.get("dir"), "frames": p.get("frames", 0), "proxy_fps": p.get("fps", 25),
                           "poster": it.get("thumb")})
            shots.append(sh)
        x["shots"] = shots
        cv = x.get("cover")
        if cv:
            for key in ("bg", "orig", "clean_bg"):
                if cv.get(key) and str(cv[key]) in items:
                    cv[key] = items[str(cv[key])]["path"]
        scenes.append(x)
    kind = K.get(d.get("kind") or "tong_ket")
    tname = d.get("theme") or kind.get("theme", "do_vang")
    theme = merge(get_theme(tname), d.get("theme_over") or {})
    subs = d.get("subtitles")
    if subs is None:
        subs = bool(theme.get("subtitles", kind.get("subtitles", False)))
    v = cfg.get("video", {})
    plan = {"engine": "media", "engine_version": VERSION, "kind": d.get("kind"), "theme": tname,
            "theme_data": theme, "scenes": scenes, "timeline": tl, "fps": int(v.get("fps", 30)),
            "seed": int(d.get("seed", 7)), "tone": "", "subtitles": bool(subs),
            "brand": brand or cfg.get("brand", {}), "corner_logo": bool(d.get("corner_logo", False))}
    cr = project.credits()
    if any(sec.get("lines") for sec in cr.get("sections", [])) and d.get("show_credits", True) and \
            any(sec.get("lines") for sec in cr["sections"][:1]):
        plan["credits"], plan["credits_dur"] = cr, 7.0
    else:
        plan["credits"], plan["credits_dur"] = {}, 0.0
    return plan


def resolve_shot(project, sh: dict) -> dict:
    """Cho xem trước: gắn đường dẫn tệp vào một cảnh quay; video thì dùng ảnh đại diện (không cần chuẩn bị)."""
    it = ((project.data.get("media") or {}).get("items") or {}).get(str(sh.get("src")))
    if it and it.get("path"):
        if it["type"] == "video":
            sh.update({"path": it.get("thumb") or it["path"], "type": "image"})
        else:
            sh.update({"path": it["path"], "type": "image"})
    return sh


def proxy_key(sh: dict) -> str:
    return f"{sh.get('src')}@{float(sh.get('in', 0)):.2f}"


def needed_proxies(project) -> list[tuple[str, dict, float]]:
    """Các đoạn video cần chuẩn bị bản xem trước: (khoá, tư liệu, độ dài cần)."""
    items = (project.data.get("media") or {}).get("items") or {}
    out = {}
    for sc in project.scenes:
        for sh in sc.get("shots") or []:
            it = items.get(str(sh.get("src")))
            if it and it.get("type") == "video":
                k = proxy_key(sh)
                out[k] = (k, it, max(float(it.get("dur") or 6), 8.0))
    return list(out.values())


def prepare_proxies(project, fps: int = 25, width: int = 1600, progress=None, cancelled=None) -> int:
    """Cắt đoạn video dùng trong cảnh thành dãy ảnh JPEG cùng số khung/giây (tắt tiếng gốc)."""
    import shutil
    import subprocess
    from ..render.video import ffmpeg_bin, popen_kwargs
    med = project.data.setdefault("media", {})
    prox = med.setdefault("proxies", {})
    todo = needed_proxies(project)
    made = 0
    for k, (key, it, dur) in enumerate(todo):
        if cancelled and cancelled():
            break
        p = prox.get(key)
        if p and os.path.isdir(p.get("dir", "")) and p.get("frames"):
            continue
        d = project.sub("cache", "video", key.replace("@", "_").replace(".", "_"))
        for f in os.listdir(d):
            os.remove(os.path.join(d, f))
        if progress:
            progress(k / max(1, len(todo)), f"Chuẩn bị đoạn video {k + 1}/{len(todo)}")
        r = subprocess.run([ffmpeg_bin(), "-y", "-v", "error", "-ss", f"{float(it.get('in', 0)):.3f}", "-i", it["path"],
                            "-t", f"{dur:.2f}", "-vf", f"fps={fps},scale='min({width},iw)':-2", "-q:v", "4", "-an",
                            os.path.join(d, "%05d.jpg")], capture_output=True, **popen_kwargs())
        n = len([f for f in os.listdir(d) if f.endswith(".jpg")])
        if r.returncode != 0 or n == 0:
            shutil.rmtree(d, ignore_errors=True)
            continue
        prox[key] = {"dir": d, "frames": n, "fps": fps}
        made += 1
    project.save()
    return made
