"""Word timings with faster-whisper (optional, for exact subtitle highlight).

job = {"model": "small" | local folder, "lang": "vi", "items": [{"id", "audio"}], "threads": int}
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import emit, main  # noqa: E402


def run(job: dict) -> None:
    from faster_whisper import WhisperModel
    m = WhisperModel(job.get("model", "small"), device="cpu", compute_type="int8",
                     cpu_threads=int(job.get("threads") or 0))
    emit("loaded")
    for i, it in enumerate(job["items"]):
        segs, _ = m.transcribe(it["audio"], language=job.get("lang", "vi"), word_timestamps=True,
                               vad_filter=False, beam_size=1)
        words = [[w.word.strip(), round(w.start, 3), round(w.end, 3)] for s in segs for w in (s.words or [])]
        emit("item", id=it["id"], words=words, index=i, total=len(job["items"]))


if __name__ == "__main__":
    main(run)
