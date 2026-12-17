"""Start an engine worker in its own process and stream its JSON lines.

The worker exits when its job is done, so model memory is freed at once.
Workers run at below-normal priority so the computer stays usable.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from typing import Callable, Iterator, Optional

from .. import paths
from ..render.video import popen_kwargs


class EngineError(Exception):
    pass


def engine_python(pack: str) -> str:
    env = os.environ.get("DVT_ENGINE_PYTHON_" + pack.upper()) or os.environ.get("DVT_ENGINE_PYTHON")
    if env:
        return env
    from .runtime import venv_python
    cand = venv_python(pack)
    if os.path.exists(cand):
        return cand
    if not getattr(sys, "frozen", False):
        return sys.executable
    raise EngineError("runtime_missing")


def workers_dir() -> str:
    return os.path.join(paths.app_dir(), "app", "workers") if not getattr(sys, "frozen", False) \
        else os.path.join(paths.app_dir(), "workers")


def base_env(threads: int = 0) -> dict:
    env = dict(os.environ)
    env["HF_HOME"] = os.path.join(paths.models_dir(), "hf")
    env["HF_HUB_DISABLE_TELEMETRY"] = "1"
    env["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    if threads:
        env["OMP_NUM_THREADS"] = str(threads)
    return env


class Worker:
    def __init__(self, script: str, job: dict, threads: int = 0, log: Optional[Callable[[str], None]] = None,
                 pack: str = "image"):
        self.pack = pack
        self.script = script
        self.job = job
        self.threads = threads
        self.log = log or (lambda m: None)
        self.proc: Optional[subprocess.Popen] = None
        self.stderr_tail: list[str] = []
        self.killed = False

    def _drain_stderr(self) -> None:
        assert self.proc and self.proc.stderr
        for raw in self.proc.stderr:
            line = raw.decode("utf-8", "replace").rstrip()
            if line:
                self.stderr_tail.append(line)
                del self.stderr_tail[:-60]

    def events(self) -> Iterator[dict]:
        py = engine_python(self.pack)
        script = os.path.join(workers_dir(), self.script)
        self.proc = subprocess.Popen([py, "-u", script], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, env=base_env(self.threads), **popen_kwargs())
        threading.Thread(target=self._drain_stderr, daemon=True).start()
        self.proc.stdin.write(json.dumps({**self.job, "threads": self.threads}, ensure_ascii=False).encode("utf-8"))
        self.proc.stdin.close()
        error = None
        for raw in self.proc.stdout:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("{"):
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            if ev.get("type") == "error":
                error = ev
                continue
            yield ev
        rc = self.proc.wait()
        if self.killed:
            raise EngineError("stopped")
        if error or rc != 0:
            msg = (error or {}).get("msg") or f"exit code {rc}"
            tail = "\n".join(self.stderr_tail[-15:])
            self.log(f"[{self.script}] {msg}\n{(error or {}).get('tb', '')}\n{tail}")
            raise EngineError(msg)

    def kill(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.killed = True
            try:
                self.proc.kill()
            except Exception:
                pass


def run_worker(script: str, job: dict, threads: int = 0, on_event: Optional[Callable[[dict], None]] = None,
               log: Optional[Callable[[str], None]] = None, cancelled: Optional[Callable[[], bool]] = None,
               pack: str = "image") -> list[dict]:
    w = Worker(script, job, threads, log, pack)
    items = []
    stop = threading.Event()

    def watch():
        while not stop.wait(0.3):
            if cancelled and cancelled():
                w.kill()
                return
    threading.Thread(target=watch, daemon=True).start()
    try:
        for ev in w.events():
            if on_event:
                on_event(ev)
            if ev.get("type") in ("item", "voices", "size"):
                items.append(ev)
    except EngineError:
        if cancelled and cancelled():
            raise InterruptedError
        raise
    finally:
        stop.set()
    return items
