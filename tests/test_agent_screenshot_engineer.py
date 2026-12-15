"""Contract tests for .claude/agents/screenshot-engineer.md."""

from __future__ import annotations

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / ".claude/agents/screenshot-engineer.md"


class ScreenshotEngineerAgentContractTests(unittest.TestCase):
    def test_engineer_spec_completeness_and_guardrails(self) -> None:
        text = SPEC.read_text(encoding="utf-8")
        self.assertGreaterEqual(len(text.splitlines()), 45)
        for token in ("name: screenshot-engineer", "model:", "tools:", "source_sha256", "runtime: \"auto\"", "fcntl", "capture", "금지"):
            self.assertIn(token, text)


if __name__ == "__main__":
    unittest.main()
