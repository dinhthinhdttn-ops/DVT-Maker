"""Cài gói AI: nhiều nút Tải về bấm cùng lúc không làm hỏng pip, và venv hỏng từ bản cũ được dựng lại."""
import glob
import os
import shutil
import threading

import pytest

from dvt.engines import runtime as RT

SMALL = {  # gói nhỏ thay cho gói thật để kiểm nhanh, cùng cách chia venv như bản thật
    "image": {"venv": "image", "label": "Ảnh", "steps": [["six==1.17.0"]]},
    "tts": {"venv": "voice", "label": "Giọng", "steps": [["idna==3.10"], ["certifi==2025.8.3"]]},
    "whisper": {"venv": "voice", "label": "Khớp chữ", "requires": ["tts"], "steps": [["packaging==25.0"]]},
}


@pytest.fixture
def small_packs(tmp_path, monkeypatch):
    monkeypatch.setenv("DVT_ROOT", str(tmp_path))
    monkeypatch.delenv("DVT_ENGINE_PYTHON", raising=False)
    monkeypatch.setattr(RT, "PACKS", SMALL)
    return tmp_path


def break_pip(venv, rel):
    hits = {os.path.realpath(f) for f in glob.glob(os.path.join(venv, "**", "pip", *rel), recursive=True)}
    assert hits
    for f in hits:
        os.remove(f)


def has(pack, mod):
    import subprocess
    return subprocess.run([RT.venv_python(pack), "-c", f"import {mod}"]).returncode == 0


def test_concurrent_downloads(small_packs):
    errs = []

    def go(p):
        try:
            RT.ensure([p])
        except Exception as e:  # noqa: BLE001
            errs.append(repr(e))
    ts = [threading.Thread(target=go, args=(p,)) for p in ("image", "tts", "whisper")]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert not errs
    assert all(RT.pack_ready(p) for p in SMALL)
    assert RT.venv_healthy(RT.venv_dir("tts")) and RT.venv_healthy(RT.venv_dir("image"))
    assert has("whisper", "packaging") and has("tts", "certifi") and has("image", "six")


def test_broken_pip_is_rebuilt(small_packs):
    RT.ensure(["tts"])
    v = RT.venv_dir("tts")
    # giống máy anh: pip trong venv voice bị thiếu tệp, gói chưa cài xong
    break_pip(v, ["_vendor", "rich", "markup.py"])
    assert not RT.venv_healthy(v)
    RT.ensure(["image"])            # không đụng venv voice
    assert not RT.venv_healthy(v)
    RT.ensure(["whisper"])          # bấm Tải về Whisper: venv voice được dựng lại, cài lại cả giọng
    assert RT.venv_healthy(v)
    assert RT.pack_ready("tts") and RT.pack_ready("whisper")
    assert has("whisper", "packaging") and has("tts", "idna") and has("tts", "certifi")


def test_broken_venv_unmarked_is_rebuilt(small_packs):
    RT.ensure(["tts"])
    v = RT.venv_dir("tts")
    break_pip(v, ["_internal", "index", "package_finder.py"])
    st = RT.installed_packs()
    st.pop("tts")
    import json
    with open(RT._state_file(), "w") as f:
        json.dump(st, f)
    RT.ensure(["whisper"])
    assert RT.venv_healthy(v) and has("whisper", "packaging") and has("tts", "certifi")
    shutil.rmtree(v)


def test_pip_breaks_mid_install(small_packs, monkeypatch):
    real = RT._run
    hit = []

    def flaky(cmd, on_line, cancelled):
        if "certifi==2025.8.3" in cmd and not hit:   # pip hỏng giữa chừng lúc cài bước thứ hai
            hit.append(1)
            break_pip(RT.venv_dir("tts"), ["_vendor", "rich", "markup.py"])
            raise RT.RuntimeError_("ModuleNotFoundError: No module named 'pip._vendor.rich.markup'")
        return real(cmd, on_line, cancelled)
    monkeypatch.setattr(RT, "_run", flaky)
    RT.ensure(["whisper"])
    assert hit and RT.venv_healthy(RT.venv_dir("tts"))
    assert has("tts", "idna") and has("tts", "certifi") and has("whisper", "packaging")


def test_network_error_is_reported(small_packs):
    with pytest.raises(RT.RuntimeError_):
        SMALL["image"]["steps"].append(["khong-co-goi-nay-dvt==9.9"])
        try:
            RT.ensure(["image"])
        finally:
            SMALL["image"]["steps"].pop()
    assert RT.venv_healthy(RT.venv_dir("image")) and not RT.pack_ready("image")
