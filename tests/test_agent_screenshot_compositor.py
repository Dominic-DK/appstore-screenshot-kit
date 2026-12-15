"""Contract tests for .claude/agents/screenshot-compositor.md."""

from __future__ import annotations

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / ".claude/agents/screenshot-compositor.md"


class ScreenshotCompositorAgentContractTests(unittest.TestCase):
    def test_compositor_spec_enforces_portrait_bg_and_no_repaint(self) -> None:
        text = SPEC.read_text(encoding="utf-8")
        self.assertGreaterEqual(len(text.splitlines()), 45)
        for token in ("name: screenshot-compositor", "model:", "tools:", "1024x1536", "ui_pixels_repainted", "_visual-qa.json", "compose", "금지"):
            self.assertIn(token, text)
        self.assertNotIn("1536x1024", text)


if __name__ == "__main__":
    unittest.main()
