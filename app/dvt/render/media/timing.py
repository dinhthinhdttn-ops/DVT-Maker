"""Mốc thời gian của bộ dựng thuyết minh.

Mốc trên hình ghi theo (mã câu, tỉ lệ trong câu), không ghi theo giây: đọc lại giọng thì hình tự khớp theo.
"""
from __future__ import annotations

import json
import os


def sentence_index(plan: dict) -> dict:
    """mã câu -> (start, end) trong timeline."""
    out = {}
    for k, s in enumerate(plan["timeline"]["sentences"]):
        sid = s.get("id")
        if sid is not None:
            out[str(sid)] = (float(s["start"]), float(s["end"]))
        out.setdefault(f"#{k}", (float(s["start"]), float(s["end"])))
    return out


def resolve(at, idx: dict, default: float = 0.0) -> float:
    """at: ["s12", 0.4] | "s12" | số giây. Câu không còn thì dùng default."""
    if at is None:
        return default
    if isinstance(at, (int, float)):
        return float(at)
    if isinstance(at, str):
        at = [at, 0.0]
    sid, frac = str(at[0]), float(at[1] if len(at) > 1 else 0.0)
    if sid not in idx:
        return default
    a, b = idx[sid]
    return a + max(0.0, min(1.0, frac)) * (b - a)


def scene_spans(plan: dict) -> list[tuple[float, float]]:
    """Khoảng thời gian của từng cảnh: cùng cách tính với bàn hồ sơ (theo câu của cảnh)."""
    from ..scene import scene_times
    return [(a, b) for a, b, _ in scene_times(plan["scenes"], plan["timeline"]["sentences"],
                                              plan["timeline"]["duration"])]


def scene_bounds(plan: dict) -> list[tuple[float, float]]:
    """Cảnh i hiện từ lúc bắt đầu tới lúc cảnh sau bắt đầu (cảnh cuối tới hết lời)."""
    sp = scene_spans(plan)
    dur = float(plan["timeline"]["duration"])
    out = []
    for i, (a, b) in enumerate(sp):
        start = 0.0 if i == 0 else a
        end = sp[i + 1][0] if i + 1 < len(sp) else dur
        out.append((start, max(start + 0.5, end)))
    return out


def _mt(p):
    try:
        return round(os.path.getmtime(p), 2)
    except (OSError, TypeError):
        return 0.0


def segment_fingerprint(plan: dict, t0: float, t1: float):
    """Những gì hiện trong khoảng [t0, t1): các cảnh giao với khoảng (kèm cảnh kề để có chuyển cảnh), câu của
    chúng, mẫu giao diện và phần chung. Dùng làm khoá đoạn video."""
    bounds = scene_bounds(plan)
    pad = 1.5
    keep = [i for i, (a, b) in enumerate(bounds) if a < t1 + pad and b > t0 - pad]
    sc = [plan["scenes"][i] for i in keep]
    files = []
    for s in sc:
        for sh in s.get("shots") or []:
            files.append(_mt(sh.get("path")))
            files.append(_mt(sh.get("proxy")))
    ids = set()
    for s in sc:
        for x in s.get("say") or []:
            if isinstance(x, dict) and x.get("id"):
                ids.add(str(x["id"]))
    sents = [s for s in plan["timeline"]["sentences"] if str(s.get("id")) in ids or s.get("scene") in keep]
    common = {k: plan.get(k) for k in ("engine", "engine_version", "theme", "theme_data", "brand", "subtitles",
                                       "fps", "kind")}
    vd = float(plan["timeline"]["duration"])
    tail = None
    if t1 >= vd - pad:
        tail = [plan.get("credits"), plan.get("credits_dur"), vd]
    return [common, keep, [bounds[i] for i in keep], sc, sents, files, tail]


def dumps(x) -> str:
    return json.dumps(x, ensure_ascii=False, sort_keys=True, default=str)
