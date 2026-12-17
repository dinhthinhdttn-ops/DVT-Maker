"""Dựng video theo đoạn, song song nhiều tiến trình con.

Mỗi tiến trình con chạy `DVT Maker --render-chunk job.json`, tự dựng lại thế giới từ plan.json (đạo cụ lấy từ
bộ đệm trên đĩa nên rất nhanh), dựng một khoảng khung hình và ghi thẳng vào một đoạn mp4. Tiến trình con in
"F <số khung>" sau mỗi khung để ứng dụng hiện tiến độ, và lưu ảnh khung mới nhất để màn hình xem trực tiếp.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import time

from .video import FrameWriter, popen_kwargs


def _cmd() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable]
    main = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "main.py")
    return [sys.executable, main]


def render_chunk(job_path: str) -> int:
    """Chạy trong tiến trình con."""
    if sys.stdout is None:          # bản đóng gói không có cửa sổ lệnh: mở lại đường ống cha đưa cho
        try:
            sys.stdout = open(1, "w", encoding="utf-8", buffering=1, closefd=False)
        except OSError:
            sys.stdout = open(os.devnull, "w")
    from PIL import Image
    from .scene import Renderer
    job = json.load(open(job_path, encoding="utf-8"))
    plan = json.load(open(job["plan"], encoding="utf-8"))
    r = Renderer(plan, job["ratio"], scale=job.get("scale", 1.0), cache_dir=job.get("cache"))
    fps = r.fps
    f0, f1 = job["f0"], job["f1"]
    w = FrameWriter(job["out"], r.W, r.H, fps, crf=job.get("crf", 20), preset=job.get("preset", "veryfast"),
                    threads=job.get("ff_threads", 1))
    last_prev = 0.0
    try:
        for n in range(f0, f1):
            fr = r.frame(n / fps)
            w.write(fr)
            if job.get("preview") and time.time() - last_prev > 1.0:
                last_prev = time.time()
                try:
                    tmp = job["preview"] + ".tmp.jpg"
                    Image.fromarray(fr).save(tmp, quality=80)
                    os.replace(tmp, job["preview"])
                except OSError:
                    pass
            print(f"F {n}", flush=True)
        w.close()
    except BaseException:
        w.abort()
        raise
    print("DONE", flush=True)
    return 0


def total_frames(plan: dict) -> int:
    from .scene import Renderer  # noqa: F401  (chỉ để cùng cách tính)
    dur = float(plan["timeline"]["duration"])
    if (plan.get("credits") or {}).get("sections"):
        dur += float(plan.get("credits_dur", 0.0))
    return int(math.ceil(dur * int(plan.get("fps", 30))))


def run_jobs(jobs: list[dict], workers: int, progress=None, should_stop=None, on_done=None) -> None:
    """Chạy các việc dựng (mỗi việc một tiến trình con), tối đa `workers` việc cùng lúc.
    jobs: [{plan, ratio, scale, cache, f0, f1, out, crf, preset, preview}]. progress(khung xong, tổng khung)."""
    import threading
    total = sum(j["f1"] - j["f0"] for j in jobs) or 1
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", PYTHONIOENCODING="utf-8")
    pending = list(jobs)
    running: list[tuple[subprocess.Popen, dict, str, list, list]] = []
    done_frames = [0]
    try:
        while pending or running:
            if should_stop and should_stop():
                raise InterruptedError
            while pending and len(running) < max(1, workers):
                job = pending.pop(0)
                jp = job["out"] + ".job.json"
                json.dump({"ff_threads": 1, **job}, open(jp, "w", encoding="utf-8"))
                p = subprocess.Popen(_cmd() + ["--render-chunk", jp], stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, env=env, **popen_kwargs())
                cnt, err = [0], [""]

                def rd(pp=p, c=cnt):
                    for line in pp.stdout:
                        if line.startswith(b"F "):
                            c[0] += 1

                def er(pp=p, e=err):
                    e[0] = pp.stderr.read().decode("utf-8", "replace")[-3000:]
                for fn in (rd, er):
                    threading.Thread(target=fn, daemon=True).start()
                running.append((p, job, jp, cnt, err))
            time.sleep(0.25)
            still = []
            for p, job, jp, cnt, err in running:
                if p.poll() is None:
                    still.append((p, job, jp, cnt, err))
                    continue
                time.sleep(0.1)
                try:
                    os.remove(jp)
                except OSError:
                    pass
                if p.returncode != 0:
                    raise RuntimeError("Lỗi khi dựng đoạn video:\n" + err[0])
                done_frames[0] += job["f1"] - job["f0"]
                if on_done:
                    on_done(job)
            running = still
            if progress:
                progress(min(total, done_frames[0] + sum(c[0] for _, _, _, c, _ in running)), total)
    except BaseException:
        for p, job, jp, _, _ in running:
            if p.poll() is None:
                p.kill()
            try:
                os.remove(jp)
            except OSError:
                pass
        raise


def render_parallel(plan_path: str, ratio: str, out_dir: str, scale: float = 1.0, workers: int = 0,
                    cache: str | None = None, crf: int = 20, preset: str = "veryfast", preview: str | None = None,
                    progress=None, should_stop=None, frame_range: tuple[int, int] | None = None,
                    prefix: str = "seg") -> list[str]:
    """Chia đều khung hình cho nhiều tiến trình; trả về danh sách đoạn mp4 theo thứ tự."""
    plan = json.load(open(plan_path, encoding="utf-8"))
    total = total_frames(plan)
    a, b = frame_range or (0, total)
    n = b - a
    workers = workers or auto_workers()
    workers = max(1, min(workers, max(1, n // 60)))
    os.makedirs(out_dir, exist_ok=True)
    step = int(math.ceil(n / workers))
    jobs = []
    for k in range(workers):
        f0, f1 = a + k * step, min(b, a + (k + 1) * step)
        if f0 < f1:
            jobs.append({"plan": plan_path, "ratio": ratio, "scale": scale, "cache": cache, "f0": f0, "f1": f1,
                         "out": os.path.join(out_dir, f"{prefix}_{k:02d}.mp4"), "crf": crf, "preset": preset,
                         "preview": preview if k == 0 else None})
    if cache:
        warm(plan, ratio, cache)
    run_jobs(jobs, workers, progress, should_stop)
    return [j["out"] for j in jobs]


def warm(plan: dict, ratio: str, cache: str) -> None:
    """Vẽ sẵn ảnh đạo cụ vào bộ đệm một lần, để các tiến trình con không cùng vẽ lại."""
    from .scene import Renderer
    Renderer(plan, ratio, scale=0.25, cache_dir=cache)


def auto_workers() -> int:
    return max(1, min(6, (os.cpu_count() or 2) - 1))
