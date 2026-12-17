import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "app"))

import pytest  # noqa: E402


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("DVT_ROOT", str(tmp_path / "root"))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    return tmp_path / "root"
