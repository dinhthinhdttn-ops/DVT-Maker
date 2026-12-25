"""Nhạc nền, tiếng động và trộn với giọng đọc (lấy từ skill DVT Crime Doc, mở rộng).

Nhạc tự tổng hợp bằng numpy, không dùng nhạc có bản quyền. Có 4 không khí: căng thẳng, buồn, khám phá, tin tức
(hoặc dùng tệp nhạc của anh). Tiếng động: máy chữ, gió lướt khi camera bay, tiếng ầm khi đóng dấu, lật giấy khi
lật trang, chớp sáng, và tiếng môi trường theo cảnh (mưa, còi xe, chuông điện thoại, phòng vắng, giấy, đồng hồ,
bàn phím). Nhạc tự hạ khi có giọng, chuẩn hoá -14 LUFS.
"""
from __future__ import annotations

import os
import subprocess
import tempfile

import numpy as np
import soundfile as sf
from scipy.signal import butter, oaconvolve, resample_poly, sosfilt

from ..render.video import ffmpeg_bin, popen_kwargs

SR = 48000


def lp(x, f, order=2):
    return sosfilt(butter(order, f, "low", fs=SR, output="sos"), x)


def hp(x, f, order=2):
    return sosfilt(butter(order, f, "high", fs=SR, output="sos"), x)


def bp(x, f1, f2, order=2):
    return sosfilt(butter(order, [f1, f2], "band", fs=SR, output="sos"), x)


def reverb_ir(sec=2.6, damp=3.2, rng=None):
    n = int(sec * SR)
    t = np.arange(n) / SR
    ir = rng.standard_normal(n) * np.exp(-damp * t)
    ir = lp(ir, 3500)
    ir[0] = 0
    return ir / np.sqrt((ir ** 2).sum())


def add(buf, sig, t0):
    i = int(t0 * SR)
    if i >= len(buf):
        return
    if i < 0:
        sig = sig[-i:]
        i = 0
    n = min(len(sig), len(buf) - i)
    if n > 0:
        buf[i:i + n] += sig[:n]


# ---------------------------------------------------------------- âm thanh đơn
def kick(rng, f0=95, f1=42, dur=0.9, amp=1.0):
    t = np.arange(int(dur * SR)) / SR
    f = f1 + (f0 - f1) * np.exp(-t * 18)
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 4.5)
    click = lp(rng.standard_normal(len(t)), 1200) * np.exp(-t * 90) * 0.25
    return amp * (s + click)


def tom(rng, f=70, dur=1.1, amp=0.7):
    t = np.arange(int(dur * SR)) / SR
    fr = f * (1 + 0.35 * np.exp(-t * 25))
    s = np.sin(2 * np.pi * np.cumsum(fr) / SR) * np.exp(-t * 3.2)
    skin = bp(rng.standard_normal(len(t)), 120, 700) * np.exp(-t * 22) * 0.35
    return amp * (s + skin)


def hat(rng, amp=0.2):
    n = int(0.08 * SR)
    t = np.arange(n) / SR
    return hp(rng.standard_normal(n), 6000) * np.exp(-t * 60) * amp


def pluck(rng, f, dur=2.2, amp=0.4):
    """Tiếng gảy/đàn nhẹ (giống piano mờ)."""
    t = np.arange(int(dur * SR)) / SR
    s = sum(np.sin(2 * np.pi * f * k * t) * np.exp(-t * (1.8 + k * 1.2)) / k ** 1.3 for k in range(1, 6))
    att = np.minimum(1, t / 0.006)
    return amp * s * att


def boom(rng, dur=4.0):
    t = np.arange(int(dur * SR)) / SR
    f = 34 + 70 * np.exp(-t * 9)
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 1.4)
    slap = bp(rng.standard_normal(len(t)), 300, 2500) * np.exp(-t * 40) * 0.6
    thud = lp(rng.standard_normal(len(t)), 180) * np.exp(-t * 8) * 1.2
    return s * 1.1 + slap + thud


def key_click(rng):
    n = int(0.06 * SR)
    t = np.arange(n) / SR
    body = bp(rng.standard_normal(n), 1800, 6000) * np.exp(-t * 170)
    tick = np.sin(2 * np.pi * rng.uniform(2600, 3400) * t) * np.exp(-t * 260) * 0.5
    thump = lp(rng.standard_normal(n), 400) * np.exp(-t * 90) * 0.8
    return (body + tick + thump) * rng.uniform(0.6, 1.0)


def bell(rng):
    t = np.arange(int(1.2 * SR)) / SR
    return (np.sin(2 * np.pi * 2100 * t) + 0.4 * np.sin(2 * np.pi * 5250 * t)) * np.exp(-t * 5) * 0.25


def whoosh(rng, dur):
    n = max(16, int(dur * SR))
    t = np.linspace(0, 1, n)
    x = rng.standard_normal(n)
    lo, hi = bp(x, 200, 900), bp(x, 900, 4000)
    return (lo * (1 - t) + hi * t * 0.6) * np.sin(np.pi * t) ** 2


def paper_flip(rng, dur=0.5):
    n = int(dur * SR)
    t = np.linspace(0, 1, n)
    x = bp(rng.standard_normal(n), 1500, 7000)
    crackle = (rng.random(n) > 0.996) * rng.standard_normal(n) * 3
    return (x * 0.6 + hp(crackle, 2000)) * np.sin(np.pi * t) ** 1.5


def shutter(rng):
    n = int(0.25 * SR)
    t = np.arange(n) / SR
    a = bp(rng.standard_normal(n), 2000, 8000) * np.exp(-t * 80)
    b = np.zeros(n)
    k = int(0.07 * SR)
    b[k:] = bp(rng.standard_normal(n - k), 1500, 6000) * np.exp(-t[:n - k] * 90) * 0.7
    return a + b


# ---------------------------------------------------------------- tiếng môi trường theo cảnh
def ambience(kind, dur, rng):
    n = int(dur * SR)
    t = np.arange(n) / SR
    if kind == "rain":
        x = bp(rng.standard_normal(n), 800, 7000) * 0.35
        drops = (rng.random(n) > 0.9993) * rng.uniform(0.3, 1.0, n)
        x += hp(np.convolve(drops, np.exp(-np.arange(400) / 60.0), "same"), 1500) * 0.8
        return x
    if kind == "siren":
        f = 760 + 220 * np.sign(np.sin(2 * np.pi * 0.7 * t))
        s = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.25
        dist = 0.4 + 0.6 * np.sin(np.pi * np.clip(t / max(1, dur), 0, 1))
        return lp(s, 2500) * dist
    if kind == "phone":
        out = np.zeros(n)
        tone = (np.sin(2 * np.pi * 440 * t) + np.sin(2 * np.pi * 480 * t)) * 0.18
        on = ((t % 4.0) < 1.6) & (t < min(dur, 9.0))
        out[on] = tone[on]
        return out
    if kind == "room":
        hum = np.sin(2 * np.pi * 50 * t) * 0.03 + np.sin(2 * np.pi * 100 * t) * 0.015
        return lp(rng.standard_normal(n), 400) * 0.12 + hum
    if kind == "paper":
        out = np.zeros(n)
        tt = rng.uniform(0.5, 2.0)
        while tt < dur - 0.6:
            add_local(out, paper_flip(rng, rng.uniform(0.3, 0.7)) * 0.5, tt)
            tt += rng.uniform(2.5, 5.0)
        return out
    if kind == "clock":
        out = np.zeros(n)
        tk = hp(rng.standard_normal(int(0.02 * SR)), 3000) * np.exp(-np.arange(int(0.02 * SR)) / 120.0)
        for k in range(int(dur)):
            add_local(out, tk * (0.5 if k % 2 else 0.35), k + 0.05)
        return out
    if kind == "keyboard":
        out = np.zeros(n)
        tt = 0.3
        while tt < dur - 0.3:
            burst = rng.integers(4, 14)
            for _ in range(burst):
                add_local(out, key_click(rng) * 0.4, tt)
                tt += rng.uniform(0.07, 0.18)
            tt += rng.uniform(0.6, 2.0)
        return out
    return np.zeros(n)


def add_local(buf, sig, t0):
    add(buf, sig, t0)


# ---------------------------------------------------------------- nhạc nền
def chord_pad(freqs, dur, rng, cutoff=700, trem=0.12):
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = np.zeros(n)
    for f in freqs:
        for det in (-0.12, 0.0, 0.13):
            ff = f * (1 + det / 100 * 6)
            ph = rng.uniform(0, 2 * np.pi)
            for k in range(1, 6):
                s += np.sin(2 * np.pi * ff * k * t + ph * k) / (k ** 1.6)
    s = lp(s, cutoff, 2)
    return s * (1 + trem * np.sin(2 * np.pi * 0.11 * t)) / (len(freqs) * 3)


PROGS = {
    "tension": [[55.0, 82.41, 130.81], [43.65, 87.31, 130.81], [49.0, 73.42, 116.54], [41.2, 82.41, 123.47]],
    "sad": [[110.0, 164.81, 261.63], [87.31, 174.61, 261.63], [130.81, 196.0, 329.63], [98.0, 146.83, 246.94]],
    "explore": [[73.42, 110.0, 174.61], [65.41, 98.0, 164.81], [58.27, 87.31, 146.83], [65.41, 98.0, 155.56]],
    "news": [[65.41, 130.81, 196.0], [87.31, 130.81, 220.0], [98.0, 146.83, 246.94], [73.42, 146.83, 220.0]],
    # Video thuyết minh
    "trang_trong": [[65.41, 130.81, 164.81, 196.0], [87.31, 130.81, 174.61, 220.0], [98.0, 146.83, 196.0, 246.94],
                    [65.41, 130.81, 164.81, 196.0]],
    "tuoi_sang": [[98.0, 196.0, 246.94, 293.66], [130.81, 196.0, 261.63, 329.63], [110.0, 220.0, 261.63, 329.63],
                  [87.31, 174.61, 220.0, 261.63]],
    "cam_hung": [[73.42, 146.83, 220.0, 293.66], [58.27, 116.54, 174.61, 233.08], [87.31, 130.81, 174.61, 261.63],
                 [65.41, 130.81, 196.0, 261.63]],
}
MOODS = {"tension": "Căng thẳng", "sad": "Buồn, lắng", "explore": "Khám phá", "news": "Tin tức",
         "trang_trong": "Trang trọng", "tuoi_sang": "Tươi sáng", "cam_hung": "Truyền cảm hứng"}


def build_music(plan, dur, rng, mood="tension"):
    starts = [s for s in plan["scene_starts"] if s is not None] or [0.0]
    nsc = len(starts)
    music = np.zeros(int(dur * SR))
    if mood == "none":
        return music
    prog = PROGS.get(mood, PROGS["tension"])
    bounds = list(starts) + [dur]
    xf = int(1.5 * SR)
    cutoff = {"tension": 700, "sad": 1200, "explore": 1000, "news": 1600, "trang_trong": 1300, "tuoi_sang": 2200,
              "cam_hung": 1800}.get(mood, 800)
    for i in range(nsc):
        a, b = bounds[i], bounds[i + 1]
        seg = chord_pad(prog[i % len(prog)], max(2.0, b - a + 1.5), rng, cutoff=cutoff)
        env = np.ones(len(seg))
        k = min(xf, len(seg) // 2)
        env[:k] = np.linspace(0, 1, k)
        env[-k:] = np.linspace(1, 0, k)
        add(music, seg * env, a - 0.75)
    t = np.arange(len(music)) / SR
    hits = plan.get("hits", [])
    d0 = starts[1] if nsc > 1 else 3.0
    d1 = starts[-1] if nsc > 2 else dur - 4
    perc = np.zeros_like(music)

    def free(tt):
        return not any(h - 2.0 < tt < h + 1.2 for h in hits)

    if mood == "tension":
        music += 0.35 * np.sin(2 * np.pi * 41.2 * t) * (0.7 + 0.3 * np.sin(2 * np.pi * 0.07 * t))
        beat = 60 / 72
        tt, k = d0, 0
        while tt < d1:
            if free(tt):
                bar = k % 8
                add(perc, kick(rng, amp=0.95), tt)
                add(perc, kick(rng, f0=80, amp=0.55), tt + beat * 0.42)
                if bar == 3:
                    add(perc, tom(rng, 64, amp=0.55), tt + beat * 2.5)
                if bar == 7:
                    for j, f in enumerate((92, 78, 66)):
                        add(perc, tom(rng, f, amp=0.45 + 0.1 * j), tt + beat * (2 + j * 0.5))
            tt += beat * 2
            k += 1
        perc = lp(perc, 2500)
    elif mood == "sad":
        beat = 60 / 60
        notes = [220.0, 261.63, 329.63, 293.66, 246.94, 196.0, 220.0, 164.81]
        tt, k = starts[0], 0
        while tt < dur - 3:
            if free(tt):
                add(perc, pluck(rng, notes[k % len(notes)], amp=0.35), tt)
            tt += beat * 2
            k += 1
    elif mood == "explore":
        beat = 60 / 96
        tt, k = d0, 0
        while tt < d1:
            if free(tt):
                base = prog[(k // 16) % len(prog)][1] * 2
                add(perc, pluck(rng, base * (1.5 if k % 4 == 2 else 1.0), dur=0.6, amp=0.18), tt)
                if k % 8 == 0:
                    add(perc, kick(rng, f0=70, amp=0.5), tt)
            tt += beat / 2
            k += 1
    elif mood == "news":
        beat = 60 / 112
        tt, k = d0, 0
        while tt < d1:
            if free(tt):
                add(perc, hat(rng, 0.18 if k % 2 else 0.1), tt)
                if k % 4 == 0:
                    add(perc, kick(rng, f0=85, amp=0.45), tt)
                if k % 16 == 12:
                    add(perc, pluck(rng, 523.25, dur=0.8, amp=0.12), tt)
            tt += beat / 2
            k += 1
    elif mood == "trang_trong":          # chậm, trống định âm nhẹ đầu mỗi nhịp lớn
        beat = 60 / 66
        tt, k = d0, 0
        while tt < d1:
            if free(tt):
                if k % 4 == 0:
                    add(perc, tom(rng, 58, dur=1.6, amp=0.42), tt)
                prog_ = prog[(k // 8) % len(prog)]
                add(perc, pluck(rng, prog_[2] * 2, dur=1.8, amp=0.10), tt + beat * 0.5)
            tt += beat
            k += 1
    elif mood == "tuoi_sang":            # gảy đàn nhanh, sáng
        beat = 60 / 104
        tt, k = d0, 0
        while tt < d1:
            if free(tt):
                ch = prog[(k // 16) % len(prog)]
                add(perc, pluck(rng, ch[1 + k % 3] * 2, dur=0.5, amp=0.16), tt)
                if k % 4 == 0:
                    add(perc, kick(rng, f0=78, amp=0.32), tt)
                if k % 2 == 1:
                    add(perc, hat(rng, 0.07), tt)
            tt += beat / 2
            k += 1
    elif mood == "cam_hung":             # tăng dần: rải hợp âm, trống chắc hơn về cuối
        beat = 60 / 90
        tt, k = d0, 0
        while tt < d1:
            if free(tt):
                ch = prog[(k // 16) % len(prog)]
                add(perc, pluck(rng, ch[k % 4] * 2, dur=0.7, amp=0.14), tt)
                prog_k = (tt - d0) / max(1, d1 - d0)
                if k % 4 == 0 or (prog_k > 0.5 and k % 2 == 0):
                    add(perc, kick(rng, f0=86, amp=0.35 + 0.3 * prog_k), tt)
            tt += beat / 2
            k += 1
    ramp = np.clip((t - d0) / max(1, d1 - d0), 0, 1)
    music += perc * (0.55 + 0.35 * ramp)
    return music


def load_music_file(path, dur):
    """Giải mã tệp nhạc của anh, lặp lại cho đủ dài, mờ dần cuối."""
    tmp = tempfile.mktemp(suffix=".wav")
    subprocess.run([ffmpeg_bin(), "-y", "-loglevel", "error", "-i", path, "-ac", "1", "-ar", str(SR), tmp],
                   check=True, **popen_kwargs())
    x, _ = sf.read(tmp, always_2d=False)
    os.remove(tmp)
    n = int(dur * SR)
    if len(x) == 0:
        return np.zeros(n)
    reps = int(np.ceil(n / len(x)))
    return np.tile(x, reps)[:n]


def build_sfx(plan, dur, rng, enabled=True):
    sfx = np.zeros(int(dur * SR))
    if not enabled:
        return sfx
    text = plan.get("typed_text", "")
    for i, tc in enumerate(plan.get("type_chars", [])):
        ch = text[i] if i < len(text) else "x"
        if ch == "\n":
            add(sfx, bell(rng), tc)
        else:
            add(sfx, key_click(rng) * (0.6 if ch == " " else 1.0), tc)
    for a, b in plan.get("transitions", []):
        add(sfx, whoosh(rng, max(0.6, b - a)) * 0.55, a)
    for t, kind in plan.get("cuts", []):
        if kind == "flip":
            add(sfx, paper_flip(rng) * 0.8, t - 0.3)
        elif kind == "flash":
            add(sfx, shutter(rng) * 0.9, t - 0.05)
        elif kind == "dip":
            add(sfx, whoosh(rng, 0.8) * 0.25, t - 0.4)
    for h in plan.get("hits", []):
        add(sfx, boom(rng), h)
    return sfx


def build_ambience(plan, dur, rng):
    amb = np.zeros(int(dur * SR))
    starts = plan.get("scene_starts", [])
    ends = starts[1:] + [plan.get("voice_duration", dur)]
    for i, kinds in enumerate(plan.get("scene_sfx", [])):
        if not kinds or starts[i] is None:
            continue
        a, b = starts[i] - 0.4, (ends[i] or dur) + 0.4
        d = max(1.0, b - a)
        for kind in kinds[:2]:
            x = ambience(kind, d, rng)
            k = min(len(x) // 2, int(0.6 * SR))
            if k:
                x[:k] *= np.linspace(0, 1, k)
                x[-k:] *= np.linspace(1, 0, k)
            add(amb, x, a)
    return amb


def env_follow(x, att=0.02, rel=0.45):
    a = np.abs(x)
    blk = int(0.01 * SR)
    nb = len(a) // blk + 1
    pad = np.zeros(nb * blk)
    pad[:len(a)] = a
    e = np.sqrt((pad.reshape(nb, blk) ** 2).mean(1))
    out = np.zeros_like(e)
    ka, kr = np.exp(-0.01 / att), np.exp(-0.01 / rel)
    v = 0.0
    for i, x_ in enumerate(e):
        k = ka if x_ > v else kr
        v = k * v + (1 - k) * x_
        out[i] = v
    return np.repeat(out, blk)[:len(a)]


def clean_voice(v):
    """Lọc tiếng ù thấp và nén nhẹ cho giọng đều hơn."""
    v = hp(v, 70)
    e = env_follow(v, 0.005, 0.15)
    thr = np.percentile(e[e > 1e-4], 85) if (e > 1e-4).any() else 0.1
    gain = np.where(e > thr, (thr / np.maximum(e, 1e-9)) ** 0.35, 1.0)
    return v * gain


def read_mono(path):
    v, sr = sf.read(path, always_2d=False)
    if v.ndim > 1:
        v = v.mean(1)
    if sr != SR:
        from math import gcd
        g = gcd(int(sr), SR)
        v = resample_poly(v, SR // g, int(sr) // g)
    return v.astype(np.float64)


def mix(voice_wav, aplan, out_wav, mood="tension", music_volume=0.5, sfx=True, music_file=None,
        lufs=-14.0, seed=7, clean=True, with_music=True):
    """Trộn giọng + nhạc + tiếng động thành out_wav (stereo 48 kHz, đã chuẩn hoá độ to)."""
    rng = np.random.default_rng(seed)
    v = read_mono(voice_wav)
    if clean:
        v = clean_voice(v)
    dur = max(float(aplan["duration"]), len(v) / SR)
    n = int(dur * SR)
    voice = np.zeros(n)
    voice[:min(n, len(v))] = v[:n]
    if not with_music:
        music = np.zeros(n)
    elif music_file and os.path.exists(music_file):
        music = load_music_file(music_file, dur)
    else:
        music = build_music(aplan, dur, rng, mood)
    fx = build_sfx(aplan, dur, rng, sfx) + (build_ambience(aplan, dur, rng) * 0.5 if sfx else 0)
    ir = reverb_ir(rng=rng)
    if not music_file:
        music = music + 0.35 * oaconvolve(music, ir)[:n]
    fx = fx + 0.45 * oaconvolve(fx, ir)[:n]

    def rms(x):
        return np.sqrt((x ** 2).mean()) + 1e-9
    nz = np.abs(voice) > 1e-3
    vr = rms(voice[nz]) if nz.any() else 0.1
    if np.abs(music).max() > 1e-6:
        music *= (vr * music_volume) / rms(music)
    fz = np.abs(fx) > 1e-4
    if fz.any():
        fx *= (vr * 0.9) / rms(fx[fz])
    e = env_follow(voice)
    duck = 1 - 0.65 * np.clip(e / (vr * 0.5), 0, 1)
    m = voice + music * duck + fx * 0.6
    fi, fo = int(0.8 * SR), min(n // 3, int(3.0 * SR))
    m[:fi] *= np.linspace(0, 1, fi)
    m[-fo:] *= np.linspace(1, 0, fo)
    stereo = np.stack([m, m], 1)
    stereo[:, 0] += 0.08 * np.roll(music * duck, 480)
    stereo[:, 1] += 0.08 * np.roll(music * duck, -480)
    stereo /= max(1e-9, np.abs(stereo).max()) / 0.9
    tmp = out_wav + ".raw.wav"
    sf.write(tmp, stereo.astype(np.float32), SR, subtype="FLOAT")
    try:
        subprocess.run([ffmpeg_bin(), "-y", "-loglevel", "error", "-i", tmp, "-af",
                        f"loudnorm=I={lufs}:TP=-1.5:LRA=11", "-ar", str(SR), out_wav], check=True,
                       **popen_kwargs())
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    return dur


def loudness(path) -> float | None:
    """Đo độ to tích hợp (LUFS) bằng ffmpeg ebur128."""
    p = subprocess.run([ffmpeg_bin(), "-hide_banner", "-nostats", "-i", path, "-af", "ebur128", "-f", "null", "-"],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, **popen_kwargs())
    txt = p.stderr.decode("utf-8", "replace")
    k = txt.rfind("I:")
    if k < 0:
        return None
    try:
        return float(txt[k + 2:].split("LUFS")[0].strip())
    except ValueError:
        return None
