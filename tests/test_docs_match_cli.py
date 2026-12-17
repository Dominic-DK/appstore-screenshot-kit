"""Every command printed in the docs must parse, because agents and people copy them verbatim."""

from __future__ import annotations

import contextlib
import io
from pathlib import Path
import re
import shlex
import unittest

from screenshot_kit import __version__
from screenshot_kit.cli import build_parser

ROOT = Path(__file__).resolve().parents[1]
DOCS = [ROOT / "README.md", ROOT / "SKILL.md", *sorted((ROOT / ".claude/agents").glob("*.md"))]


def _documented_commands(path: Path) -> list[list[str]]:
    commands = []
    for block in re.findall(r"```bash\n(.*?)```", path.read_text(encoding="utf-8"), re.S):
        for line in block.replace("\\\n", " ").splitlines():
            words = shlex.split(line, comments=True)
            if len(words) > 2 and words[0] == "python3" and (words[1] == "$KIT" or words[1].endswith("/kit.py")):
                commands.append(words[2:])
    return commands


class DocsMatchCliTests(unittest.TestCase):
    def test_documented_commands_parse(self) -> None:
        for doc in DOCS:
            commands = _documented_commands(doc)
            self.assertTrue(commands, f"{doc.name} documents no command")
            for argv in commands:
                with self.subTest(doc=doc.name, argv=" ".join(argv)):
                    err = io.StringIO()
                    try:
                        with contextlib.redirect_stderr(err):
                            build_parser().parse_args(argv)
                    except SystemExit:
                        self.fail(err.getvalue())

    def test_docs_never_need_the_package_to_be_installed(self) -> None:
        for doc in DOCS:
            self.assertNotIn("-m screenshot_kit", doc.read_text(encoding="utf-8"), doc.name)

    def test_readme_installs_the_skill_where_the_docs_run_it(self) -> None:
        folder = "$HOME/.agents/skills/appstore-screenshot-kit"
        for doc in DOCS[1:]:
            self.assertIn(f"{folder}/kit.py", doc.read_text(encoding="utf-8"), doc.name)
        self.assertIn(f"ln -s $HOME/appstore-screenshot-kit {folder}\n", DOCS[0].read_text(encoding="utf-8"))

    def test_local_links_exist(self) -> None:
        for doc in DOCS:
            for target in re.findall(r"\]\(([^)#]+)\)", doc.read_text(encoding="utf-8")):
                if not target.startswith("http"):
                    self.assertTrue((ROOT / target).exists(), f"{doc.name} -> {target}")

    def test_versions_agree(self) -> None:
        self.assertIn(f'version = "{__version__}"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertIn(f"## {__version__} ", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
