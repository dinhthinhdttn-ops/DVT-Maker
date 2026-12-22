"""DVT Maker: start here. One window at a time; closing it ends every model process."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SERVER = "dvt-maker-single"


def kill_children_on_exit() -> None:
    """Windows: put this process in a job object so every worker it starts dies with it, even after a crash."""
    if os.name != "nt":
        return
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.windll.kernel32

        class IO(ctypes.Structure):
            _fields_ = [(n, ctypes.c_ulonglong) for n in ("r", "w", "o", "rb", "wb", "ob")]

        class BASIC(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class EXT(ctypes.Structure):
            _fields_ = [("Basic", BASIC), ("Io", IO), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        job = k32.CreateJobObjectW(None, None)
        info = EXT()
        info.Basic.LimitFlags = 0x2000          # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
        k32.AssignProcessToJobObject(job, k32.GetCurrentProcess())
        globals()["_job"] = job                  # keep the handle open for the life of the app
    except Exception:  # noqa: BLE001
        pass


def main() -> int:
    if "--render-chunk" in sys.argv:
        from dvt.render.chunk import render_chunk
        return render_chunk(sys.argv[sys.argv.index("--render-chunk") + 1])
    if "--selftest-packs" in sys.argv:
        i = sys.argv.index("--selftest-packs")
        from dvt.selftest import run_packs
        return run_packs(sys.argv[i + 1] if len(sys.argv) > i + 1 else "selftest_packs")
    if "--selftest" in sys.argv:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        i = sys.argv.index("--selftest")
        out = sys.argv[i + 1] if len(sys.argv) > i + 1 else "selftest_out"
        from dvt.selftest import run
        return run(out)
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QFont, QGuiApplication
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtWidgets import QApplication

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName("DVT Maker")
    from PySide6.QtGui import QIcon
    from dvt import paths as _p
    app.setWindowIcon(QIcon(_p.asset_path("icons", "app.png")))

    # one instance: a second start just brings the first window up
    sock = QLocalSocket()
    sock.connectToServer(SERVER)
    if sock.waitForConnected(300):
        sock.write(b"show")
        sock.waitForBytesWritten(300)
        return 0
    QLocalServer.removeServer(SERVER)
    server = QLocalServer()
    server.listen(SERVER)

    kill_children_on_exit()
    from dvt import config as C
    C.load()
    from dvt.ui import fonts
    fonts.apply(app)

    splash = None
    try:
        from dvt.ui.splash import Splash
        splash = Splash()
        splash.show()
        splash.pump(0.9)
        splash.set_message("Đang nạp các trang")
    except Exception:  # noqa: BLE001
        splash = None
    from dvt.ui.main_window import MainWindow
    w = MainWindow(app)

    def raise_window():
        c = server.nextPendingConnection()
        if c:
            c.readAll()
        w.showNormal()
        w.raise_()
        w.activateWindow()
    server.newConnection.connect(raise_window)
    w.show()
    if splash is not None:
        splash.finish(w)
    code = app.exec()
    server.close()
    return code


if __name__ == "__main__":
    sys.exit(main())
