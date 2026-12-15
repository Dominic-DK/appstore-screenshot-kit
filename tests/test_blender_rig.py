"""Unit tests for procedural Blender Cycles 3D rig module."""

from __future__ import annotations

import unittest

from screenshot_kit.blender_rig import BLENDER_WORKER_SCRIPT, find_blender_executable


class BlenderRigTests(unittest.TestCase):
    def test_worker_script_compiles_cleanly(self) -> None:
        code = compile(BLENDER_WORKER_SCRIPT, "blender_rig_worker.py", "exec")
        self.assertIsNotNone(code)

    def test_missing_explicit_blender_raises(self) -> None:
        with self.assertRaises(FileNotFoundError):
            find_blender_executable("/nonexistent/path/to/blender")


if __name__ == "__main__":
    unittest.main()
