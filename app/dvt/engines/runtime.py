"""The engine runtime: a private Python in <Root>/Runtime/venv where the AI packs are installed on demand.

The installer ships a small standalone Python (no admin rights, nothing added to the system).
Each pack is installed once, with pinned versions that were tested in CI.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
from typing import Callable, Optional

from .. import paths
from ..render.video import popen_kwargs

# Each pack lives in its own venv (<Root>/Runtime/<venv>) so pinned versions never clash.
# Pins come from the CI runs in ci/probe_models.py.
PACKS: dict[str, dict] = {
    "image": {"venv": "image", "label": "Tạo ảnh (OpenVINO)", "size_mb": 420,
              "steps": [["--index-url", "https://download.pytorch.org/whl/cpu", "torch==2.15.0", "torchvision==0.29.2"],
                        ["openvino==2026.5.1", "openvino-tokenizers==2026.5.1.0", "optimum==2.3.1",
                         "optimum-intel==2.4.0", "diffusers==0.43.0", "transformers==5.15.1", "tokenizers==0.22.2",
                         "huggingface_hub==1.33.0", "hf-xet==1.8.2", "numpy==2.4.6", "pillow==13.0.0",
                         "safetensors==0.8.0", "nncf==3.5.0", "scipy==1.17.1"]]},
    "tts": {"venv": "voice", "label": "Giọng nói (VieNeu)", "size_mb": 160,
            "steps": [["--no-deps", "vieneu==3.8.7"],
                      ["sea-g2p==0.11.0", "onnxruntime==1.32.0", "numpy==2.4.6", "soundfile==0.14.0", "soxr==1.2.0",
                       "kaldi-native-fbank==1.23.3", "tokenizers==0.23.3", "huggingface_hub==2.7.0", "hf-xet==1.8.2",
                       "PyYAML==6.0.4", "librosa==0.11.0"]]},
    "tts_en": {"venv": "voice", "label": "Giọng tiếng Anh (Kokoro)", "size_mb": 90,
               "steps": [["kokoro-onnx==0.6.1", "espeakng-loader==0.2.4", "phonemizer==3.6.0", "onnxruntime==1.32.0",
                          "numpy==2.4.6", "soundfile==0.14.0", "huggingface_hub==2.7.0", "hf-xet==1.8.2"]]},
    "whisper": {"venv": "voice", "label": "Khớp chữ (Whisper)", "size_mb": 110,
                "requires": ["tts"],
                "steps": [["faster-whisper==1.2.1", "ctranslate2==4.9.3", "av==18.1.1"]]},
}

PACK_OF_KIND = {"image": "image", "tts": "tts", "tts_en": "tts_en", "whisper": "whisper"}


def bundled_python() -> str:
    """The Python that creates the venv: the one shipped by the installer, else the current one (dev)."""
    if getattr(sys, "frozen", False):
        exe = os.path.join(paths.install_dir(), "python", "python.exe" if os.name == "nt" else "bin/python3")
        if os.path.exists(exe):
            return exe
    return sys.executable


def venv_dir(pack: str) -> str:
    return os.path.join(paths.runtime_dir(), PACKS[pack]["venv"])


def venv_python(pack: str) -> str:
    v = venv_dir(pack)
    return os.path.join(v, "Scripts", "python.exe") if os.name == "nt" else os.path.join(v, "bin", "python")


def _state_file() -> str:
    return os.path.join(paths.runtime_dir(), "packs.json")


def installed_packs() -> dict:
    try:
        with open(_state_file(), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _spec_sig(name: str) -> str:
    return json.dumps(PACKS[name]["steps"])


def pack_ready(name: str) -> bool:
    if os.environ.get("DVT_ENGINE_PYTHON"):
        return True   # dev / CI: engines provided by the caller
    return installed_packs().get(name) == _spec_sig(name) and os.path.exists(venv_python(name))


def _mark(name: str) -> None:
    st = installed_packs()
    st[name] = _spec_sig(name)
    os.makedirs(paths.runtime_dir(), exist_ok=True)
    with open(_state_file(), "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


class RuntimeError_(Exception):
    pass


def _run(cmd: list[str], on_line: Callable[[str], None], cancelled: Callable[[], bool]) -> None:
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, **popen_kwargs())
    tail: list[str] = []
    assert p.stdout
    for raw in p.stdout:
        line = raw.decode("utf-8", "replace").rstrip()
        if line:
            tail.append(line)
            del tail[:-40]
            on_line(line)
        if cancelled():
            p.kill()
            raise RuntimeError_("cancelled")
    if p.wait() != 0:
        raise RuntimeError_("\n".join(tail[-15:]))


# One install at a time: the Settings rows, the pipeline and the selftest can all ask at once, and two pip
# processes writing into the same venv leave pip itself half-installed (the 0.1.0 "Tải về" bug).
_LOCK = threading.RLock()

# Importing these touches every part of pip that an install needs.
_PIP_PROBE = ("import pip._internal.cli.main, pip._internal.cli.main_parser, pip._internal.commands.install, "
              "pip._internal.index.package_finder, pip._internal.self_outdated_check, pip._vendor.rich.markup")


def venv_healthy(venv: str) -> bool:
    """True when the venv's Python runs and its pip is complete."""
    py = os.path.join(venv, "Scripts", "python.exe") if os.name == "nt" else os.path.join(venv, "bin", "python")
    if not os.path.exists(py):
        return False
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    try:
        r = subprocess.run([py, "-c", _PIP_PROBE], capture_output=True, env=env, timeout=120, **popen_kwargs())
    except Exception:
        return False
    return r.returncode == 0


def _forget_venv(venv_name: str) -> None:
    st = installed_packs()
    st = {k: v for k, v in st.items() if k not in PACKS or PACKS[k]["venv"] != venv_name}
    os.makedirs(paths.runtime_dir(), exist_ok=True)
    with open(_state_file(), "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def repair_venv(name: str, log: Callable[[str], None] = lambda m: None) -> bool:
    """If the pack's venv exists but is broken, delete it (and the marks of every pack in it) so it is rebuilt.
    Returns True when something was removed."""
    v = venv_dir(name)
    if not os.path.exists(v) or venv_healthy(v):
        return False
    log(f"Môi trường {PACKS[name]['venv']} bị hỏng, đang dựng lại")
    shutil.rmtree(v, ignore_errors=True)
    if os.path.exists(v):   # a file still in use: move it aside so a fresh venv can be made
        os.replace(v, v + f".old{os.getpid()}")
    _forget_venv(PACKS[name]["venv"])
    return True


def ensure(names: list[str], progress: Optional[Callable[[str, float], None]] = None,
           log: Optional[Callable[[str], None]] = None, cancelled: Callable[[], bool] = lambda: False) -> None:
    """Create the venvs if needed and install every missing pack. progress(label, fraction)."""
    if not _LOCK.acquire(blocking=False):
        if progress:
            progress("Đang chờ mục khác cài xong", 0.0)
        _LOCK.acquire()
    try:
        _ensure(names, progress, log, cancelled)
    finally:
        _LOCK.release()


def _ensure(names, progress, log, cancelled) -> None:
    progress = progress or (lambda t, f: None)
    log = log or (lambda m: None)
    want: list[str] = []
    for n in names:
        for r in PACKS[n].get("requires", []) + [n]:
            if r not in want:
                want.append(r)
    if all(pack_ready(n) for n in want):
        return
    # Something has to be installed: first make sure the venvs it goes into are not broken
    # (a venv left half-done by 0.1.0 is rebuilt here, and the packs in it are installed again).
    for vname in dict.fromkeys(PACKS[n]["venv"] for n in want):
        first = next(n for n in want if PACKS[n]["venv"] == vname)
        repair_venv(first, log)
    todo = [n for n in want if not pack_ready(n)]
    steps = [(n, s) for n in todo for s in PACKS[n]["steps"]]
    for i, (name, args) in enumerate(steps):
        base = i / len(steps)
        label = PACKS[name]["label"]
        progress(label, base)
        py = venv_python(name)
        vname = PACKS[name]["venv"]
        if not os.path.exists(py):
            os.makedirs(paths.runtime_dir(), exist_ok=True)
            shutil.rmtree(venv_dir(name), ignore_errors=True)
            # The pip that ensurepip puts in the venv is complete and tested; it is not upgraded.
            _run([bundled_python(), "-m", "venv", venv_dir(name)], log, cancelled)
            if not venv_healthy(venv_dir(name)):
                raise RuntimeError_("Không tạo được môi trường Python cho " + label)
        seen = [0]

        def on_line(line: str, _base=base, _label=label):
            log(line)
            if re.match(r"^(Collecting|Downloading|Installing collected|Successfully)", line):
                seen[0] += 1
                progress(_label, min(_base + (1 / len(steps)) * min(0.95, seen[0] / 40), 0.999))

        cmd = [py, "-m", "pip", "install", "--progress-bar", "off", "--prefer-binary", *args]
        try:
            _run(cmd, on_line, cancelled)
        except RuntimeError_ as e:
            if str(e) == "cancelled" or venv_healthy(venv_dir(name)):
                raise
            # pip itself broke mid-install: rebuild the venv once and redo this pack from its first step
            repair_venv(name, log)
            _run([bundled_python(), "-m", "venv", venv_dir(name)], log, cancelled)
            for other in want[:want.index(name) + 1]:
                if PACKS[other]["venv"] != vname:
                    continue
                for a in PACKS[other]["steps"]:
                    _run([py, "-m", "pip", "install", "--progress-bar", "off", "--prefer-binary", *a], on_line, cancelled)
                if other != name:
                    _mark(other)
        if args is PACKS[name]["steps"][-1]:
            _mark(name)
    progress("ok", 1.0)
