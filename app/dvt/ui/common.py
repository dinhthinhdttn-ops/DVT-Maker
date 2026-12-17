"""Helpers shared by the pages."""
from __future__ import annotations

import json
import os
import subprocess
import sys

from .. import paths

# Preset voices of VieNeu-TTS v3 Turbo (read from the model in CI). ★ = recommended.
PRESET_VOICES = [
 [
  "★ Adam bựa — Nam · Bắc · Phong cách tự nhiên",
  "Adam bựa"
 ],
 [
  "★ Trúc Ly — Nữ · Bắc · Phong cách tự nhiên",
  "Trúc Ly"
 ],
 [
  "★ Thiện Minh — Nam · Bắc · Phong cách kể chuyện",
  "Thiện Minh"
 ],
 [
  "★ Mai Anh — Nữ · Bắc · Phong cách tin tức",
  "Mai Anh"
 ],
 [
  "★ Hải Đăng — Nam · Bắc · Phong cách tự nhiên",
  "Hải Đăng"
 ],
 [
  "★ Thùy Dung — Nữ · Nam · Phong cách tin tức",
  "Thùy Dung"
 ],
 [
  "★ Thiền Tâm Đức — Nam · Bắc · Phong cách kể chuyện",
  "Thiền Tâm Đức"
 ],
 [
  "★ Ngọc Huyền — Nữ · Bắc · Giọng đọc tự nhiên",
  "Ngọc Huyền"
 ],
 [
  "★ Quang Sơn — Nam · Trung · Phong cách tự nhiên",
  "Quang Sơn"
 ],
 [
  "★ Ngọc Trân — Nữ · Trung · Phong cách tự nhiên",
  "Ngọc Trân"
 ],
 [
  "Minh Đức — Nam · Bắc · Phong cách tin tức",
  "Minh Đức"
 ],
 [
  "Phạm Tuyên — Nam · Bắc · Phong cách tự nhiên",
  "Phạm Tuyên"
 ],
 [
  "Thái Sơn — Nam · Nam · Phong cách kể chuyện",
  "Thái Sơn"
 ],
 [
  "Xuân Vĩnh — Nam · Bắc · Phong cách tự nhiên",
  "Xuân Vĩnh"
 ],
 [
  "Thanh Bình — Nam · Bắc · Phong cách kể chuyện",
  "Thanh Bình"
 ],
 [
  "Ngọc Linh — Nữ · Bắc · Phong cách kể chuyện",
  "Ngọc Linh"
 ],
 [
  "Đoan Trang — Nữ · Bắc · Phong cách tự nhiên",
  "Đoan Trang"
 ],
 [
  "Thục Đoan — Nữ · Nam · Phong cách kể chuyện",
  "Thục Đoan"
 ],
 [
  "Minh Triết — Nam · Nam · Phong cách tin tức",
  "Minh Triết"
 ],
 [
  "Mỹ Duyên — Nữ · Nam · Phong cách đọc truyện",
  "Mỹ Duyên"
 ],
 [
  "Quỳnh Anh — Nữ · Bắc · Phong cách đọc truyện",
  "Quỳnh Anh"
 ],
 [
  "Đức Trí — Nam · Nam · Phong cách đọc truyện",
  "Đức Trí"
 ],
 [
  "Kim Thanh — Nữ · Nam · Phong cách đọc truyện",
  "Kim Thanh"
 ],
 [
  "Adam — Nam · Nam · Giọng đọc tự nhiên",
  "Adam"
 ],
 [
  "Quốc Tuấn — Nam · Bắc · Phong cách tự nhiên",
  "Quốc Tuấn"
 ]
]


def repolish(w) -> None:
    w.style().unpolish(w)
    w.style().polish(w)


def open_path(p: str) -> None:
    if not p or not os.path.exists(p):
        return
    if os.name == "nt":
        os.startfile(p)  # noqa: S606
    elif sys.platform == "darwin":
        subprocess.Popen(["open", p])
    else:
        subprocess.Popen(["xdg-open", p])


def my_voices() -> list[dict]:
    root = paths.sub("Voices")
    out = []
    for name in sorted(os.listdir(root)):
        d = os.path.join(root, name)
        if os.path.exists(os.path.join(d, "sample.wav")):
            meta = {}
            try:
                meta = json.load(open(os.path.join(d, "voice.json"), encoding="utf-8"))
            except Exception:
                pass
            out.append({"name": name, "dir": d, **meta})
    return out


def voice_options() -> list[tuple[str, str]]:
    """Giọng VieNeu có sẵn và giọng anh tự nhân bản (thư mục Voices)."""
    opts = [(f"clone:{v['name']}", "🎙 " + v["name"]) for v in my_voices()]
    opts += [(key, label) for label, key in PRESET_VOICES]
    return opts


def ensure_model(key: str, log=None) -> None:
    """Install the model's Python pack and download its files if they are missing (runs in a background thread)."""
    from ..engines import models as M
    from ..engines import runtime as RT
    from ..engines.runner import run_worker
    m = M.BY_KEY[key]
    pack = RT.PACK_OF_KIND[m.kind]
    if not RT.pack_ready(pack):
        RT.ensure([pack], log=log)
    if not M.is_installed(key):
        run_worker("download_worker.py", {"sources": [list(s) for s in m.sources()],
                                          "dest": None if m.cache else M.model_dir(key)}, pack=pack, log=log)
        M.mark_installed(key)


from PySide6.QtCore import QObject, Signal  # noqa: E402


class Bg(QObject):
    """Run a function in a background thread; deliver the result on the UI thread."""
    done = Signal(object)
    error = Signal(str)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self.fn = fn

    def start(self):
        import threading

        def run():
            try:
                self.done.emit(self.fn())
            except Exception as e:  # noqa: BLE001
                self.error.emit(str(e)[:500] or repr(e))
        threading.Thread(target=run, daemon=True).start()
        return self


def to_wav48(src: str, dst: str, max_sec: float = 15.0) -> str:
    from ..render.video import ffmpeg_bin, run
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    run([ffmpeg_bin(), "-y", "-loglevel", "error", "-i", src, "-t", str(max_sec), "-ac", "1", "-ar", "48000",
         "-af", "silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse",
         dst])
    return dst
