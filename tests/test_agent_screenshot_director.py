"""Contract tests for .claude/agents/screenshot-director.md."""

from __future__ import annotations

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / ".claude/agents/screenshot-director.md"


class ScreenshotDirectorAgentContractTests(unittest.TestCase):
    def test_director_spec_completeness_and_guardrails(self) -> None:
        text = SPEC.read_text(encoding="utf-8")
        self.assertGreaterEqual(len(text.splitlines()), 45)
        for token in ("name: screenshot-director", "model:", "tools:", "release_locales", "1024x1536", "preflight", "금지"):
            self.assertIn(token, text)
        self.assertNotIn("1536x1024", text)


if __name__ == "__main__":
    unittest.main()
