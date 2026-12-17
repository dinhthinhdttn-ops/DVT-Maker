"""Where things live.

Data root: ``D:\\DVT Maker`` when a D: drive exists, else ``C:\\DVT Maker``
(never deep inside AppData). It can be changed in Settings; the choice is kept
in a tiny pointer file in the user profile so the tool finds it next time.
"""
from __future__ import annotations

import json
import os
import sys

APP_NAME = "DVT Maker"


def app_dir() -> str:
    """Folder of the installed program (or the repo when run from source)."""
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def install_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return app_dir()


def asset_path(*parts: str) -> str:
    return os.path.join(app_dir(), "assets", *parts)


def _pointer_file() -> str:
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, APP_NAME, "root.json")


def default_root() -> str:
    env = os.environ.get("DVT_ROOT")
    if env:
        return env
    if os.name == "nt":
        try:
            import ctypes
            fixed = ctypes.windll.kernel32.GetDriveTypeW("D:\\") == 3   # a hard disk, not a DVD or USB stick
        except Exception:
            fixed = False
        if fixed and os.path.exists("D:\\"):
            return "D:\\" + APP_NAME
        return "C:\\" + APP_NAME
    return os.path.join(os.path.expanduser("~"), APP_NAME)


def data_root() -> str:
    env = os.environ.get("DVT_ROOT")
    if env:
        return env
    try:
        with open(_pointer_file(), encoding="utf-8") as f:
            r = json.load(f).get("root")
            if r:
                return r
    except Exception:
        pass
    return default_root()


def set_data_root(path: str) -> None:
    p = _pointer_file()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"root": path}, f, ensure_ascii=False)


def sub(*parts: str, make: bool = True) -> str:
    p = os.path.join(data_root(), *parts)
    if make:
        os.makedirs(p, exist_ok=True)
    return p


def videos_dir() -> str: return sub("Videos")
def models_dir() -> str: return sub("Models")
def runtime_dir() -> str: return sub("Runtime")
def projects_dir() -> str: return sub("Projects")
def voices_dir() -> str: return sub("Voices")
def logs_dir() -> str: return sub("Logs")
def music_dir() -> str: return sub("Music")
def library_dir() -> str: return sub("Library")
def cache_dir() -> str: return sub("Cache")
def settings_file() -> str: return os.path.join(sub(), "settings.json")
