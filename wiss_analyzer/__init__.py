"""
WISS End-to-End Investment Analysis Tool.

Sets up sys.path to enable imports from the parent Tool/ directory.
"""
import sys
from pathlib import Path

_PARENT_DIR = str(Path(__file__).resolve().parent.parent)
if _PARENT_DIR not in sys.path:
    sys.path.insert(0, _PARENT_DIR)
