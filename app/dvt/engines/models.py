"""AI models the tool can download after install, and the Python packs they need."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

from .. import paths


@dataclass
class ModelInfo:
    key: str
    kind: str            # image | tts (Vietnamese) | tts_en (English) | whisper
    label: str
    repo: str
    pack: str
    size_mb: int         # approximate download
    ram_gb: float        # RAM needed while running
    license: str
    allow: list[str] | None = None
    note: str = ""
    default: bool = False
    # extra (repo, allow) pairs; "cache" models are kept in the HF cache because the engine looks them up there
    extra: list = field(default_factory=list)
    cache: bool = False
    available: bool = True

    def sources(self) -> list[tuple[str, list[str] | None]]:
        return [(self.repo, self.allow)] + list(self.extra)


MODELS: list[ModelInfo] = [
    ModelInfo("sdxl_turbo", "image", "SDXL Turbo (OpenVINO int8)", "rupeshs/sdxl-turbo-openvino-int8",
              "image", 3500, 5.0, "Stability AI Community (miễn phí thương mại khi doanh thu < 1 triệu USD/năm)",
              default=True, note="Nhanh, 1 bước, 512x512",
              extra=[("rupeshs/taesdxl-openvino", None)]),
    ModelInfo("vieneu_turbo", "tts", "VieNeu-TTS v3 Turbo", "pnnbao-ump/VieNeu-TTS-v3-Turbo",
              "tts", 650, 2.5, "Apache 2.0", default=True, note="Giọng Việt 48kHz, nhân bản giọng",
              allow=["onnx_update/*", "denoiser.onnx", "speaker_encoder.onnx", "*.json", "*.txt", "*.yaml"],
              extra=[("OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano-ONNX", None)], cache=True),
    ModelInfo("whisper_small", "whisper", "Whisper small (khớp từng chữ)", "Systran/faster-whisper-small",
              "whisper", 470, 1.5, "MIT", default=True,
              note="Nghe lại giọng đọc để bắt câu đọc sai, phụ đề nhấn đúng từng chữ"),
]

BY_KEY = {m.key: m for m in MODELS}


def model_dir(key: str) -> str:
    return os.path.join(paths.models_dir(), key)


def _marker(key: str) -> str:
    return os.path.join(model_dir(key), ".dvt_ok")


def is_installed(key: str) -> bool:
    # VieNeu keeps its files in HF_HOME; every model leaves a marker once its download finished
    return os.path.exists(_marker(key))


def mark_installed(key: str, info: dict | None = None) -> None:
    os.makedirs(model_dir(key), exist_ok=True)
    with open(_marker(key), "w", encoding="utf-8") as f:
        json.dump(info or {}, f)


def total_ram_gb() -> float:
    try:
        if os.name == "nt":
            import ctypes

            class MEMSTAT(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            st = MEMSTAT()
            st.dwLength = ctypes.sizeof(MEMSTAT)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
            return st.ullTotalPhys / 1024 ** 3
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemTotal"):
                    return int(line.split()[1]) / 1024 ** 2
    except Exception:
        pass
    return 8.0


def cpu_threads() -> int:
    return max(1, os.cpu_count() or 4)


# Which voice engine reads which video language
TTS_FOR_LANG = {"vi": "vieneu_turbo", "en": "kokoro_en"}


def tts_for_lang(lang: str) -> str:
    return TTS_FOR_LANG.get((lang or "vi")[:2], "vieneu_turbo")


# Kokoro v1.0 English voices: (id, label). a = American, b = British; f = female, m = male
KOKORO_VOICES = [
    ("af_heart", "Heart (Mỹ, nữ)"), ("af_bella", "Bella (Mỹ, nữ)"), ("af_nicole", "Nicole (Mỹ, nữ, thì thầm)"),
    ("af_aoede", "Aoede (Mỹ, nữ)"), ("af_kore", "Kore (Mỹ, nữ)"), ("af_sarah", "Sarah (Mỹ, nữ)"),
    ("af_nova", "Nova (Mỹ, nữ)"), ("af_sky", "Sky (Mỹ, nữ)"), ("af_alloy", "Alloy (Mỹ, nữ)"),
    ("af_jessica", "Jessica (Mỹ, nữ)"), ("af_river", "River (Mỹ, nữ)"),
    ("am_michael", "Michael (Mỹ, nam)"), ("am_fenrir", "Fenrir (Mỹ, nam)"), ("am_puck", "Puck (Mỹ, nam)"),
    ("am_echo", "Echo (Mỹ, nam)"), ("am_eric", "Eric (Mỹ, nam)"), ("am_liam", "Liam (Mỹ, nam)"),
    ("am_onyx", "Onyx (Mỹ, nam)"), ("am_adam", "Adam (Mỹ, nam)"), ("am_santa", "Santa (Mỹ, nam)"),
    ("bf_emma", "Emma (Anh, nữ)"), ("bf_isabella", "Isabella (Anh, nữ)"), ("bf_alice", "Alice (Anh, nữ)"),
    ("bf_lily", "Lily (Anh, nữ)"),
    ("bm_george", "George (Anh, nam)"), ("bm_fable", "Fable (Anh, nam)"), ("bm_lewis", "Lewis (Anh, nam)"),
    ("bm_daniel", "Daniel (Anh, nam)"),
]
KOKORO_DEFAULT = "af_heart"


def recommended_image_engine() -> str:
    """The best image engine that runs on this machine."""
    for m in MODELS:
        if m.kind == "image" and m.available and total_ram_gb() >= m.ram_gb + 2:
            return m.key
    return "sdxl_turbo"
