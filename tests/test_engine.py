import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from opff.engine import EngineError, run


class EngineTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)
        source = Path(__file__).resolve().parents[1] / "examples" / "minimal"
        self.pack = self.root / "pack"
        shutil.copytree(source, self.pack)
        (self.pack / "OPFF_AGENT.md").write_text(
            """---
opff_agent_version: "0.1"
commands:
  - id: fixture-check
    access: read_only
---
""",
            encoding="utf-8",
        )
        self.registry = self.root / "host-commands.json"

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def write_registry(self, argv: list[str]) -> None:
        self.registry.write_text(
            json.dumps(
                {
                    "version": 1,
                    "commands": {
                        "fixture-check": {
                            "access": "read_only",
                            "argv": argv,
                            "timeout_seconds": 10,
                        }
                    },
                }
            ),
            encoding="utf-8",
        )

    def test_runs_fixed_host_command_after_strict_validation(self) -> None:
        self.write_registry([sys.executable, "-c", "print('CHECK_OK')"])
        receipt = run(self.pack, self.registry, "fixture-check")
        self.assertEqual(receipt["outcome"], "command_passed")
        self.assertEqual(receipt["stdout"], "CHECK_OK\n")

    def test_refuses_pack_borne_executable_argument(self) -> None:
        script = self.pack / "checks.py"
        script.write_text("print('unsafe')\n", encoding="utf-8")
        self.write_registry([sys.executable, "checks.py"])
        with self.assertRaisesRegex(EngineError, "inside the pack"):
            run(self.pack, self.registry, "fixture-check")

    def test_refuses_pack_symlinks(self) -> None:
        outside = self.root / "outside.txt"
        outside.write_text("outside\n", encoding="utf-8")
        (self.pack / "outside-link").symlink_to(outside)
        self.write_registry([sys.executable, "-c", "print('CHECK_OK')"])
        with self.assertRaisesRegex(EngineError, "may not contain symlinks"):
            run(self.pack, self.registry, "fixture-check")


if __name__ == "__main__":
    unittest.main()
