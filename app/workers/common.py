"""Shared helpers for engine workers.

Workers run in their own process with the engine Python, read one JSON job on
stdin, print JSON lines on stdout and exit, so all model memory goes back to
the system as soon as the job ends.
"""
import json
import os
import sys
import traceback

_out = sys.stdout
# keep library chatter away from the JSON channel
sys.stdout = sys.stderr


def emit(kind: str, **kw) -> None:
    _out.write(json.dumps({"type": kind, **kw}, ensure_ascii=False) + "\n")
    _out.flush()


def read_job() -> dict:
    data = sys.stdin.buffer.read().decode("utf-8")
    return json.loads(data)


def main(fn) -> None:
    try:
        job = read_job()
        threads = job.get("threads")
        if threads:
            for k in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
                os.environ.setdefault(k, str(threads))
        fn(job)
        emit("done")
    except KeyboardInterrupt:
        emit("error", msg="cancelled")
        sys.exit(2)
    except Exception as e:  # report and exit non-zero
        emit("error", msg=repr(e), tb=traceback.format_exc()[-4000:])
        sys.exit(1)


class HubProgress:
    """tqdm-compatible class that reports download bytes as JSON lines."""

    def __init__(self, *a, **kw):
        self.total = kw.get("total") or 0
        self.n = 0
        self.desc = kw.get("desc", "")
        self.disable = False
        self._last = -1

    def update(self, n=1):
        self.n += n or 0
        pct = int(self.n * 100 / self.total) if self.total else 0
        if pct != self._last:
            self._last = pct
            emit("download", file=str(self.desc), done=self.n, total=self.total)

    def close(self):
        pass

    def set_description(self, d=None, refresh=True):
        self.desc = d or ""

    def refresh(self):
        pass

    def reset(self, total=None):
        self.total = total or 0
        self.n = 0

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __iter__(self):
        return iter(())

    @classmethod
    def get_lock(cls):
        import threading
        return threading.RLock()

    @classmethod
    def set_lock(cls, lock):
        pass
