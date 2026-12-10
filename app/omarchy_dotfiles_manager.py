#!/usr/bin/env python3
"""Compatibility entry point for launchers from the PySide6 release."""
import os
from pathlib import Path
import sys

if __name__ == "__main__":
    launcher = Path(__file__).resolve().parent.parent / "launch"
    os.execv(launcher, [str(launcher), *sys.argv[1:]])
