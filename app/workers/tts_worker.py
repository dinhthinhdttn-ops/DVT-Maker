"""Vietnamese TTS with VieNeu-TTS v3 Turbo (ONNX, CPU).

job = {"precision": "fp32"|"int8", "threads": int,
       "items": [{"id", "text", "voice": preset name | None, "ref_audio": path | None, "out": wav}],
       "phoneme_dict": {...}, "speed": 1.0}
Also: {"action": "voices"} lists preset voices; {"action": "denoise", "src", "out"} cleans a sample.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import emit, main  # noqa: E402


def run(job: dict) -> None:
    t = time.time()
    emit("stage", name="load")
    from vieneu import Vieneu
    tts = Vieneu(precision=job.get("precision", "fp32"), threads=int(job.get("threads") or 0))
    emit("loaded", sec=round(time.time() - t, 1))
    action = job.get("action", "speak")
    if action == "voices":
        emit("voices", voices=[list(v) for v in tts.list_preset_voices()])
        return
    if action == "denoise":
        tts.denoise(job["src"], out_path=job["out"])
        emit("item", id="denoise", out=job["out"])
        return
    pd = job.get("phoneme_dict") or None
    import numpy as np
    import soundfile as sf
    speed = float(job.get("speed") or 1.0)
    for i, it in enumerate(job["items"]):
        t = time.time()
        kw = {}
        if it.get("ref_audio"):
            kw["ref_audio"] = it["ref_audio"]
        elif it.get("voice"):
            kw["voice"] = it["voice"]
        if pd:
            kw["phoneme_dict"] = pd
        audio = tts.infer(it["text"], **kw)
        audio = np.asarray(audio, dtype=np.float32)
        sr = tts.sample_rate
        if abs(speed - 1.0) > 0.01 and len(audio):
            import librosa
            audio = librosa.effects.time_stretch(audio, rate=speed)
        os.makedirs(os.path.dirname(it["out"]) or ".", exist_ok=True)
        sf.write(it["out"], audio, sr, subtype="PCM_16")
        emit("item", id=it["id"], out=it["out"], sec=round(time.time() - t, 2), dur=round(len(audio) / sr, 3),
             index=i, total=len(job["items"]))


if __name__ == "__main__":
    main(run)
