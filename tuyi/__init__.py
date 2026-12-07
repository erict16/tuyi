"""图译 Tuyi. Agent entry: python -m tuyi translate INPUT, or tuyi translate INPUT once installed from PyPI."""
import importlib
import os
import sys

# Installed from PyPI the backend lives inside this package (tuyi/backend); the code imports it as "backend".
if "backend" not in sys.modules and os.path.isdir(os.path.join(os.path.dirname(__file__), "backend")):
    sys.modules["backend"] = importlib.import_module("tuyi.backend")


def main() -> int:
    from backend.cli import main as run

    return run()
