#!/usr/bin/env python3
"""Run appstore-screenshot-kit from any app folder without installing it: `python3 <this folder>/kit.py <command>`."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from screenshot_kit.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
