"""Ghép giọng đọc thành voice.wav + timeline, khớp tệp giọng có sẵn với kịch bản, nghe lại bằng Whisper.

Timeline: {"duration", "sentences": [{"scene", "text", "start", "end", "keywords"}], "source"}.
"""
from __future__ import annotations

import os
import re
import subprocess
import unicodedata
from difflib import SequenceMatcher

import numpy as np
import soundfile as sf

from ..render.video import ffmpeg_bin, popen_kwargs

SR = 48000
LEAD = 2.2
GAP_SENT = 0.38
GAP_SCENE = 0.85
TAIL = 3.0


def norm_words(s: str) -> list[str]:
    s = unicodedata.normalize("NFC", (s or "").lower())
    s = re.sub(r"[^\w\s]", " ", s)
    return s.split()


def similarity(a: str, b: str) -> float:
    wa, wb = norm_words(a), norm_words(b)
    if not wa and not wb:
        return 1.0
    return SequenceMatcher(a=wa, b=wb, autojunk=False).ratio()


def load_audio(path: str) -> np.ndarray:
    """Đọc mọi định dạng (mp3, m4a, wav…) thành mono 48 kHz."""
    if path.lower().endswith(".wav"):
        try:
            a, sr = sf.read(path, always_2d=False)
            if a.ndim > 1:
                a = a.mean(1)
            if sr == SR:
                return a.astype(np.float32)
        except Exception:  # noqa: BLE001
            pass
    tmp = path + ".tmp48k.wav"
    subprocess.run([ffmpeg_bin(), "-y", "-loglevel", "error", "-i", path, "-ac", "1", "-ar", str(SR), tmp],
                   check=True, **popen_kwargs())
    a, _ = sf.read(tmp, always_2d=False)
    os.remove(tmp)
    return a.astype(np.float32)


def trim(a, thr=0.01):
    idx = np.where(np.abs(a) > thr)[0]
    if len(idx) == 0:
        return a
    s = max(0, idx[0] - int(0.02 * SR))
    e = min(len(a), idx[-1] + int(0.06 * SR))
    return a[s:e]


def assemble(parts: list[dict], out_wav: str, lead=LEAD, gap_sent=GAP_SENT, gap_scene=GAP_SCENE,
             tail=TAIL) -> dict:
    """parts: [{scene, text, wav, keywords}] theo thứ tự đọc. Ghép thành một tệp, trả về timeline."""
    chunks = [np.zeros(int(lead * SR), np.float32)]
    t = lead
    sents = []
    prev_scene = None
    for p in parts:
        if prev_scene is not None:
            g = gap_scene if p["scene"] != prev_scene else gap_sent
            g += float(p.get("pause", 0.0))
            chunks.append(np.zeros(int(g * SR), np.float32))
            t += g
        w = trim(load_audio(p["wav"]))
        sents.append({"scene": p["scene"], "text": p["text"], "start": round(t, 3),
                      "end": round(t + len(w) / SR, 3), "keywords": p.get("keywords", []), "id": p.get("id")})
        chunks.append(w)
        t += len(w) / SR
        prev_scene = p["scene"]
    chunks.append(np.zeros(int(tail * SR), np.float32))
    audio = np.concatenate(chunks)
    audio = audio / max(1e-6, float(np.abs(audio).max())) * 0.89
    sf.write(out_wav, audio, SR, subtype="PCM_16")
    return {"duration": round(len(audio) / SR, 3), "sentences": sents, "source": "tts"}


def align_words(sents: list[dict], words: list) -> int:
    """Gán start/end cho từng câu theo mốc từng từ của Whisper. Trả về số câu khớp được."""
    toks = []
    for w, a, b in words:
        for t in norm_words(w):
            toks.append((t, a, b))
    hyp = [t for t, _, _ in toks]
    ref, owner = [], []
    for i, s in enumerate(sents):
        w = norm_words(s["text"])
        ref += w
        owner += [i] * len(w)
    sm = SequenceMatcher(a=ref, b=hyp, autojunk=False)
    r2h = {}
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            r2h[blk.a + k] = blk.b + k
    ok = 0
    for i, s in enumerate(sents):
        idx = [r2h[j] for j in range(len(ref)) if owner[j] == i and j in r2h]
        s.pop("start", None)
        if idx:
            s["start"], s["end"] = float(toks[min(idx)][1]), float(toks[max(idx)][2])
            ok += 1
    fill_missing(sents)
    return ok


def fill_missing(sents):
    for i, s in enumerate(sents):
        if "start" not in s:
            prev = sents[i - 1]["end"] if i else 0.0
            nxt = next((x["start"] for x in sents[i + 1:] if "start" in x), prev + 3)
            s["start"], s["end"] = prev + 0.1, max(prev + 0.5, nxt - 0.1)


def silences(audio: np.ndarray, min_len=0.18):
    hop = int(0.01 * SR)
    n = len(audio) // hop
    if n == 0:
        return [], 0.0, 0.0
    e = np.sqrt((audio[:n * hop].reshape(n, hop) ** 2).mean(1))
    thr = max(1e-4, np.percentile(e, 95) * 0.06)
    quiet = e < thr
    gaps = []
    i = 0
    while i < n:
        if quiet[i]:
            j = i
            while j < n and quiet[j]:
                j += 1
            if (j - i) * 0.01 >= min_len:
                gaps.append((i * 0.01, j * 0.01))
            i = j
        else:
            i += 1
    voiced = np.where(~quiet)[0]
    if len(voiced) == 0:
        return gaps, 0.0, n * 0.01
    return gaps, voiced[0] * 0.01, voiced[-1] * 0.01 + 0.01


def align_silence(sents: list[dict], audio: np.ndarray) -> None:
    """Dự phòng khi không có Whisper: ranh giới câu đặt vào khoảng lặng gần vị trí ước tính theo số chữ."""
    gaps, t0, t1 = silences(audio)
    inner = [g for g in gaps if t0 + 0.3 < (g[0] + g[1]) / 2 < t1 - 0.3]
    L = np.array([max(1, len(norm_words(s["text"]))) for s in sents], float)
    want = list(t0 + (t1 - t0) * np.cumsum(L)[:-1] / L.sum())
    bounds = []
    last = t0
    for k, w in enumerate(want):
        cands = [g for g in inner if g[0] > last + 0.4]
        if cands:
            # ưu tiên khoảng lặng dài và gần vị trí ước tính
            g = min(cands, key=lambda g: abs((g[0] + g[1]) / 2 - w) - 0.8 * (g[1] - g[0]))
            if abs((g[0] + g[1]) / 2 - w) < max(2.5, (t1 - t0) / len(sents)):
                bounds.append(g)
                last = g[1]
                continue
        bounds.append((w, w))
        last = w
    starts = [t0] + [b[1] for b in bounds]
    ends = [b[0] for b in bounds] + [t1]
    for s, a, b in zip(sents, starts, ends):
        s["start"], s["end"] = round(float(a), 3), round(float(max(b, a + 0.3)), 3)


def import_voice(src: str, sents: list[dict], out_wav: str, words: list | None = None) -> dict:
    """Tệp giọng có sẵn (mp3/wav) -> voice.wav 48 kHz + timeline khớp với các câu."""
    audio = load_audio(src)
    tail = np.zeros(int(TAIL * SR), np.float32)
    full = np.concatenate([audio, tail])
    full = full / max(1e-6, float(np.abs(full).max())) * 0.89
    sf.write(out_wav, full, SR, subtype="PCM_16")
    sents = [dict(s) for s in sents]
    src_kind = "silence"
    if words:
        ok = align_words(sents, words)
        if ok >= max(1, len(sents) * 0.6):
            src_kind = "whisper"
        else:
            align_silence(sents, audio)
    else:
        align_silence(sents, audio)
    return {"duration": round(len(full) / SR, 3), "sentences": sents, "source": "import-" + src_kind}


def cut_sentences(voice_wav: str, timeline: dict, out_dir: str) -> list[dict]:
    """Cắt từng câu ra tệp riêng (để Whisper nghe lại)."""
    os.makedirs(out_dir, exist_ok=True)
    a = load_audio(voice_wav)
    items = []
    for k, s in enumerate(timeline["sentences"]):
        i0, i1 = int(max(0, s["start"] - 0.1) * SR), int((s["end"] + 0.15) * SR)
        p = os.path.join(out_dir, f"s{k:03d}.wav")
        sf.write(p, a[i0:i1], SR, subtype="PCM_16")
        items.append({"id": k, "audio": p})
    return items


def recheck(timeline: dict, heard: dict, spoken: dict, threshold=0.75) -> list[dict]:
    """So lời Whisper nghe được với lời cần đọc. heard: {idx: text}, spoken: {idx: lời đọc}.
    Trả về các câu đáng ngờ để anh nghe lại."""
    bad = []
    for k, s in enumerate(timeline["sentences"]):
        h = heard.get(k)
        if h is None:
            continue
        ref = spoken.get(k, s["text"])
        sim = similarity(ref, h)
        s["heard"] = h
        s["sim"] = round(sim, 2)
        if sim < threshold:
            bad.append({"index": k, "scene": s["scene"], "text": ref, "heard": h, "sim": round(sim, 2)})
    return bad
