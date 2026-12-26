"""
Test setup: make `src` importable and keep EZLife's files out of the real
%APPDATA% (logs and config go to a throwaway folder).
"""
import os
import sys
import tempfile

os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ezlife-tests-")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import types  # noqa: E402

import pytest  # noqa: E402

# No real tooltip windows while testing (tkinter from a worker thread).
_tooltip = types.ModuleType("utils.tooltip")
_tooltip.show_tooltip = lambda *args, **kwargs: None
sys.modules["utils.tooltip"] = _tooltip


@pytest.fixture
def config(tmp_path):
    from core.config import Config
    return Config(str(tmp_path / "config.json"))


@pytest.fixture
def exe(tmp_path):
    """Create a fake .exe on disk and return its path."""
    def make(name):
        path = tmp_path / name
        path.write_bytes(b"")
        return str(path)
    return make
