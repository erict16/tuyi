"""图译 Tuyi. Agent entry: python -m tuyi translate INPUT, or tuyi translate INPUT once installed from PyPI."""
import importlib
import os
import sys

# Installed from PyPI (wheel or editable) the backend is exposed as tuyi.backend; the code imports it as "backend".
if "backend" not in sys.modules:
    try:
        sys.modules["backend"] = importlib.import_module("tuyi.backend")
    except ModuleNotFoundError:
        _repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if os.path.isdir(os.path.join(_repo_root, "backend")) and _repo_root not in sys.path:
            sys.path.insert(0, _repo_root)


def main() -> int:
    from backend.cli import main as run

    return run()
