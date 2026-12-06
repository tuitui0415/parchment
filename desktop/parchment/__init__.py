"""Parchment's independent desktop editor."""
from pathlib import Path
import sys

ROOT = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[2]))
CORE_PATH = ROOT / 'game/hermann_studio'
if str(CORE_PATH) not in sys.path:
    sys.path.insert(0, str(CORE_PATH))
