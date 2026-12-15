"""Contract tests for .claude/agents/screenshot-qa.md."""

from __future__ import annotations

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / ".claude/agents/screenshot-qa.md"


class ScreenshotQAAgentContractTests(unittest.TestCase):
    def test_qa_spec_enforces_contact_sheets_and_release_seal(self) -> None:
        text = SPEC.read_text(encoding="utf-8")
        self.assertGreaterEqual(len(text.splitlines()), 45)
        for token in ("name: screenshot-qa", "model:", "tools:", "release_ready", "--release", "approve", "sheets", "금지"):
            self.assertIn(token, text)


if __name__ == "__main__":
    unittest.main()
