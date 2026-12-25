"""Xem trước mẫu giao diện của Video thuyết minh: dựng vài khung hình nhỏ bằng chính bộ dựng thật."""
from __future__ import annotations

import os
from functools import lru_cache

import numpy as np
from PySide6.QtGui import QImage, QPixmap

from .. import paths


def _photos() -> list[str]:
    from .. import sample_media as SM
    d = os.path.join(paths.data_root(), "preview_media")
    os.makedirs(d, exist_ok=True)
    out = []
    for i, (kind, banner, col) in enumerate(SM.THEMES[:4]):
        p = os.path.join(d, f"p{i}.jpg")
        if not os.path.exists(p):
            SM.photo(kind, banner, col, 11 + i, 800, 533).save(p, quality=85)
        out.append(p)
    return out


def sample_plan(theme: str) -> dict:
    from ..render.media.themes import get
    ph = _photos()
    sents = [{"id": "s0", "scene": 0, "text": "Tổng kết công tác năm.", "start": 0.4, "end": 3.0, "keywords": []},
             {"id": "s1", "scene": 1, "text": "Vận động được 129.100.000 đồng và 101 suất quà.", "start": 3.2,
              "end": 7.0, "keywords": []}]
    scenes = [{"id": "c0", "layout": "bia", "part": 1, "say": [{"id": "s0", "display": sents[0]["text"]}],
               "cover": {"mode": "mau", "kicker": "PHẦN 1", "lines": [
                   {"text": "TỔNG KẾT CÔNG TÁC NĂM 2026", "role": "title"},
                   {"text": "Mẫu giao diện xem trước", "role": "sub"}]}},
              {"id": "c1", "layout": "anh_khoi", "part": 1, "title": "CHĂM LO NGƯỜI NGHÈO",
               "say": [{"id": "s1", "display": sents[1]["text"]}],
               "shots": [{"path": ph[1], "type": "image", "at": ["s1", 0.0]},
                         {"path": ph[2], "type": "image", "at": ["s1", 0.5]}],
               "blocks": [{"type": "so_lieu", "items": [
                   {"value": "129.100.000 đồng", "label": "tiền ủng hộ", "at": ["s1", 0.1]},
                   {"value": "101 suất quà", "label": "trao hộ khó khăn", "at": ["s1", 0.4]}]}]}]
    return {"engine": "media", "theme": theme, "theme_data": get(theme), "fps": 25, "scenes": scenes,
            "timeline": {"duration": 7.6, "sentences": sents}, "brand": {"logo": ""}, "credits": {},
            "subtitles": False}


def to_pixmap(a: np.ndarray) -> QPixmap:
    a = np.ascontiguousarray(a)
    h, w = a.shape[:2]
    return QPixmap.fromImage(QImage(a.data, w, h, 3 * w, QImage.Format_RGB888).copy())


@lru_cache(maxsize=24)
def theme_frames(theme: str, ratio: str = "16x9") -> tuple:
    """Hai khung hình (bìa, cảnh có số liệu) của một mẫu, cỡ nhỏ."""
    from ..render.media.renderer import MediaRenderer
    r = MediaRenderer(sample_plan(theme), ratio, scale=0.25 if ratio == "16x9" else 0.2,
                      cache_dir=os.path.join(paths.data_root(), "preview_media", "cache"))
    return tuple(r.frame(t) for t in (2.95, 6.6))


def scene_plan(project, sc: dict, cover: dict | None = None) -> tuple[dict, float]:
    """Kế hoạch dựng chỉ một cảnh (để xem trước bìa, bố cục). Câu chưa đọc giọng thì ước 0,32 giây mỗi chữ."""
    from ..render.media.themes import get, merge
    d = project.data
    tl = (d.get("voice") or {}).get("timeline") or {}
    real = {str(s.get("id")): s for s in tl.get("sentences") or []}
    sents, t = [], 0.4
    for s in sc.get("say") or []:
        r = real.get(str(s.get("id")))
        dur = (r["end"] - r["start"]) if r else max(1.2, 0.32 * len((s.get("display") or "").split()))
        sents.append({"id": s.get("id"), "scene": 0, "text": s.get("display", ""), "start": t, "end": t + dur,
                      "keywords": []})
        t += dur + 0.25
    one = dict(sc)
    if cover is not None:
        one["cover"] = cover
    th = d.get("theme") or "do_vang"
    plan = {"engine": "media", "theme": th, "theme_data": merge(get(th), d.get("theme_over") or {}), "fps": 25,
            "scenes": [one], "timeline": {"duration": t + 0.8, "sentences": sents},
            "brand": {"logo": (d.get("brand") or {}).get("logo", "")}, "credits": {}, "subtitles": False}
    import copy
    from ..story.media_plan import resolve_shot
    one["shots"] = [resolve_shot(project, dict(s)) for s in copy.deepcopy(one.get("shots") or [])]
    one["shots"] = [s for s in one["shots"] if s.get("path")]
    return plan, t + 0.8


def scene_frames(project, sc: dict, cover: dict | None = None, n: int = 6, width: int = 480) -> list:
    from ..render.media.renderer import MediaRenderer
    plan, dur = scene_plan(project, sc, cover)
    r = MediaRenderer(plan, "16x9", scale=width / 1920, cache_dir=os.path.join(project.folder, "cache", "preview"))
    return [r.frame(0.2 + (dur - 0.4) * i / max(1, n - 1)) for i in range(n)]
