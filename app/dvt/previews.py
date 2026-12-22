"""Video xem thử ngắn cho mỗi mẫu phối: mỗi kiểu dựng một cảnh mẫu, dựng bản nhẹ 480p.

Mẫu có sẵn được dựng sẵn lúc đóng bản cài (assets/previews). Mẫu anh tự phối được dựng lần đầu khi bấm Xem thử
rồi giữ trong thư mục Cache."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile

from . import paths
from .story import styles as S

SAMPLE = {   # chữ trên đạo cụ của cảnh mẫu, theo kiểu dựng
    "desk": ("Bàn hồ sơ", {"type": "folder", "label": "HỒ SƠ VỤ ÁN", "lines": ["Mẫu xem thử", "Năm 2024"],
                           "stamp": "MẬT"}),
    "board": ("Tường điều tra", {"type": "board", "center": "ĐƯỜNG DÂY", "items": ["Người A", "Công ty B", "Tài khoản C"]}),
    "map": ("Bản đồ", {"type": "map", "title": "Hành trình", "pins": [{"name": "Hà Nội"}, {"name": "Đà Nẵng"},
                                                                      {"name": "TP.HCM"}], "route": True}),
    "notebook": ("Sổ tay", {"type": "notebook", "title": "Nhật ký", "lines": ["1990: bắt đầu", "2001: bị bắt",
                                                                            "2003: xét xử"]}),
    "screen": ("Màn hình", {"type": "chart", "title": "Doanh thu", "kind": "bar", "unit": "tỷ đồng",
                            "labels": ["2021", "2022", "2023"], "values": [10, 14, 9], "source": "Mẫu"}),
    "newsroom": ("Bàn biên tập", {"type": "newspaper", "name": "TIN TỨC", "headline": "Tiêu đề lớn của vụ việc",
                                  "sub": "Mẫu xem thử"}),
}
TONES = ["night_lamp", "cold_blue", "old_brown"]
CAMS = ["push", "pan", "orbit"]


def builtin_path(key: str) -> str:
    return paths.asset_path("previews", f"{key}.mp4")


def cache_path(key: str, styles: list[str]) -> str:
    h = hashlib.sha1(json.dumps(styles).encode()).hexdigest()[:10]
    return os.path.join(paths.cache_dir(), "previews", f"{key}_{h}.mp4")


def find(key: str) -> str:
    """Video xem thử đã có của mẫu phối (hoặc rỗng)."""
    m = S.MIXES.get(key)
    if not m:
        return ""
    for p in (builtin_path(key) if not m.get("custom") else "", cache_path(key, m["styles"])):
        if p and os.path.exists(p):
            return p
    return ""


def make(key: str, out: str = "", workers: int = 2) -> str:
    """Dựng video xem thử cho mẫu phối key. Trả về đường dẫn tệp mp4."""
    import numpy as np
    import soundfile as sf

    from . import config as C
    from .pipeline import Hooks, Steps
    from .story.project import Project, new_sentence
    from .text import normalize
    mix = S.MIXES[key]
    out = out or cache_path(key, mix["styles"])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="dvt_preview_")
    try:
        p = Project.create("Xem thử " + mix["label"], "case", root=tmp)
        scenes = []
        for i, st in enumerate(mix["styles"][:3]):
            name, main = SAMPLE.get(st, SAMPLE["desk"])
            scenes.append({"id": f"c{i + 1:02d}", "title": name, "style": st, "tone": TONES[i % 3],
                           "camera": CAMS[i % 3], "frame": "group", "transition": "fly" if i else "fly",
                           "hit": i == 0, "main": json.loads(json.dumps(main)),
                           "extras": [{"type": "polaroid", "art": "silhouette", "caption": "Ảnh minh hoạ"}],
                           "say": [new_sentence(f"{mix['label']}: {S.SCENE_STYLES[st]['label']}.", "", ["S1"],
                                                [S.SCENE_STYLES[st]['label']])]})
        p.data["script"] = {"title": p.title, "hook": "", "warning": "", "scenes": scenes}
        p.data["sources"] = [{"id": "S1", "kind": "link", "url": "", "title": "Mẫu", "outlet": "Mẫu", "used": True}]
        p.save()
        cfg = C.load()
        cfg["whisper"]["enabled"] = False
        cfg["image"]["ai_fill"] = False
        cfg["video"]["workers"] = workers
        cfg["brand"] = dict(cfg.get("brand") or {}, logo="", intro="", outro="")
        steps = Steps(p, cfg, Hooks())
        nz = normalize.Normalizer({}, "nghìn")
        for x in p.sentences():      # “giọng” lặng 3,2 giây để nghe được nhạc nền của mẫu
            sp = nz.spoken(x["spoken"])
            sig = np.random.default_rng(0).normal(0, 0.0008, int(3.2 * 48000)).astype(np.float32)
            sf.write(os.path.join(p.sub("voice"), steps.voice_key(sp) + ".wav"), sig, 48000)
        steps.voice()
        draft = steps.draft("16x9")
        shutil.copy2(draft, out)
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":      # python -m dvt.previews <thư mục>: dựng sẵn mọi mẫu có sẵn (dùng khi đóng gói)
    import sys
    d = sys.argv[1] if len(sys.argv) > 1 else os.path.join(paths.app_dir(), "assets", "previews")
    os.makedirs(d, exist_ok=True)
    for k in S.MIX_ORDER:
        print(k, make(k, os.path.join(d, f"{k}.mp4")), flush=True)
