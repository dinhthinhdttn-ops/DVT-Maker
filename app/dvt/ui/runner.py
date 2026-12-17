"""Chạy một bước nặng (Gemini, giọng, dựng video) ở luồng nền để cửa sổ không bị đơ. Mỗi lúc một việc."""
from __future__ import annotations

import threading
import time
import traceback

from PySide6.QtCore import QObject, Signal

from ..pipeline import Hooks, Steps, Stopped


class Runner(QObject):
    started = Signal(str)
    progress = Signal(str, float, str)        # bước, 0..1, chữ
    eta = Signal(float)                       # giây còn lại, -1 chưa biết
    log = Signal(str)
    event = Signal(str, dict)
    finished = Signal(str, object)
    failed = Signal(str, str)
    stopped = Signal(str)

    def __init__(self, state):
        super().__init__()
        self.state = state
        self._cancel = threading.Event()
        self.name = ""
        self._t0 = 0.0
        self._last = (0.0, 0.0)

    @property
    def busy(self) -> bool:
        return bool(self.name)

    def cancel(self) -> None:
        self._cancel.set()

    def _prog(self, stage, frac, text):
        self.progress.emit(stage, frac, text)
        now = time.time()
        if frac > 0.03 and now - self._last[0] > 1.0:
            el = now - self._t0
            self.eta.emit(el * (1 - frac) / frac if frac < 0.999 else 0)
            self._last = (now, frac)

    def run(self, name: str, fn, label: str = "") -> bool:
        """fn(steps) chạy ở luồng nền. Trả False nếu đang có việc khác."""
        if self.busy or self.state.project is None:
            return False
        self.name = name
        self._cancel.clear()
        self._t0 = time.time()
        proj = self.state.project
        hooks = Hooks(progress=self._prog, log=self.log.emit, cancelled=self._cancel.is_set,
                      event=lambda k, d: self.event.emit(k, d))
        steps = Steps(proj, self.state.cfg, hooks)
        self.started.emit(label or name)

        def work():
            try:
                res = fn(steps)
                self.name = ""
                self.finished.emit(name, res)
            except (Stopped, InterruptedError):
                self.name = ""
                self.stopped.emit(name)
            except Exception as e:  # noqa: BLE001
                self.name = ""
                msg = str(e) or e.__class__.__name__
                self.log.emit("LỖI: " + msg + "\n" + traceback.format_exc(limit=4))
                self.failed.emit(name, msg)
        threading.Thread(target=work, daemon=True).start()
        return True
