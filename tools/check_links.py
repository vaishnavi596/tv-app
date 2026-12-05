"""Scheduled workflow entry point; keep the app and scheduled checker on one implementation."""
from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
runpy.run_path(str(ROOT / "src" / "check_links.py"), run_name="__main__")
