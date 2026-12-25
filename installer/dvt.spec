# PyInstaller spec: one folder build of the window app. Run from the repo root:  pyinstaller installer/dvt.spec
import os
import sys
ROOT = os.path.abspath(".")
sys.path.insert(0, os.path.join(ROOT, "app"))
from PyInstaller.utils.hooks import collect_submodules  # noqa: E402
# khối hình của Video thuyết minh nạp theo tên (importlib): khai báo để bản đóng gói có đủ
MEDIA_BLOCKS = collect_submodules("dvt.render.media.blocks")
a = Analysis(
    [os.path.join(ROOT, "app", "main.py")],
    pathex=[os.path.join(ROOT, "app")],
    datas=[(os.path.join(ROOT, "assets"), "assets"), (os.path.join(ROOT, "app", "workers"), "workers")],
    hiddenimports=["PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets", "soundfile", "scipy.signal", "PySide6.QtSvg", "PySide6.QtNetwork", "docx", "pypdf", "tzdata",
                   "dvt.selftest"] + MEDIA_BLOCKS,
    excludes=["tkinter", "torch", "matplotlib", "IPython", "pytest",
              "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
              "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.QtQuick3D", "PySide6.QtCharts",
              "PySide6.QtDataVisualization", "PySide6.QtGraphs", "PySide6.QtPdf", "PySide6.QtPdfWidgets",
              "PySide6.QtBluetooth", "PySide6.QtPositioning", "PySide6.QtLocation", "PySide6.QtSensors",
              "PySide6.QtSerialPort", "PySide6.QtRemoteObjects", "PySide6.QtScxml", "PySide6.QtDesigner",
              "PySide6.QtHelp", "PySide6.QtSql", "PySide6.QtTextToSpeech", "PySide6.QtWebSockets",
              "PySide6.QtHttpServer", "PySide6.QtSpatialAudio", "PySide6.QtNfc"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="DVT Maker", console=False,
          icon=os.path.join(ROOT, "installer", "dvt.ico"), version=None, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="DVT Maker", upx=False)
