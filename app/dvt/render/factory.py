"""Chọn bộ dựng theo plan["engine"]: "desk" (bàn hồ sơ 2.5D, mặc định) hoặc "media" (Video thuyết minh).

Mọi nơi cần một bộ dựng (dựng đoạn, vẽ sẵn bộ đệm, trộn âm thanh, ảnh bìa, gói CapCut) đều gọi make_renderer, để
hai bộ dựng dùng chung một đường đi. Bộ dựng nào cũng có W, H, fps, duration, frame(t), audio_plan() và groups.
"""
from __future__ import annotations

ENGINES = ("desk", "media")


def engine_of(plan: dict) -> str:
    e = (plan or {}).get("engine") or "desk"
    return e if e in ENGINES else "desk"


def make_renderer(plan: dict, ratio: str, scale: float = 1.0, cache_dir: str | None = None):
    if engine_of(plan) == "media":
        from .media.renderer import MediaRenderer
        return MediaRenderer(plan, ratio, scale=scale, cache_dir=cache_dir)
    from .scene import Renderer
    return Renderer(plan, ratio, scale=scale, cache_dir=cache_dir)


def warm(plan: dict, ratio: str, cache: str) -> None:
    """Vẽ sẵn phần tĩnh vào bộ đệm trên đĩa một lần, để các tiến trình con không cùng vẽ lại."""
    if engine_of(plan) == "media":
        from .media.renderer import warm as mw
        mw(plan, ratio, cache)
        return
    from .scene import Renderer
    Renderer(plan, ratio, scale=0.25, cache_dir=cache)


def scene_ranges_sec(plan: dict) -> list[tuple[float, float]]:
    """Khoảng thời gian từng cảnh (giây), cùng cách tính cho cả hai bộ dựng."""
    if engine_of(plan) == "media":
        from .media.timing import scene_spans
        return [(a, b) for a, b in scene_spans(plan)]
    from .scene import scene_times
    return [(a, b) for a, b, _ in scene_times(plan["scenes"], plan["timeline"]["sentences"],
                                              plan["timeline"]["duration"])]
