"""Ensure the backend/ dir is importable as the `app` package for pytest runs."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
