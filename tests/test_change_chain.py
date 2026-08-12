import shutil
import tempfile
import unittest
from pathlib import Path

from opff.change_chain import validate_change_chain


class ChangeChainTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        root = Path(__file__).resolve().parents[1]
        source = root / "examples" / "vnext-change-chain"
        self.pack = Path(self.tempdir.name) / "pack"
        shutil.copytree(source, self.pack)
        self.expected_head = (
            root / "examples" / "vnext-change-chain.expected-head"
        ).read_text(encoding="ascii").strip()

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def rules(self) -> set[str]:
        return {
            problem.rule
            for problem in validate_change_chain(
                self.pack, expected_head=self.expected_head
            ).errors
        }

    def test_fixture_is_anchored_and_valid(self) -> None:
        report = validate_change_chain(self.pack, expected_head=self.expected_head)
        self.assertEqual(report.errors, [])
        self.assertEqual(report.head, self.expected_head)
        self.assertEqual(report.canonical_file_count, 3)

    def test_unanchored_chain_is_not_green(self) -> None:
        report = validate_change_chain(self.pack)
        self.assertIn(
            "history_recency_unknown",
            {problem.rule for problem in report.errors},
        )

    def test_rejects_rewritten_committed_bytes(self) -> None:
        path = self.pack / "judgment" / "rules" / "example-rule.md"
        path.write_text(path.read_text(encoding="utf-8") + "rewritten\n", encoding="utf-8")
        self.assertIn("file_hash", self.rules())

    def test_rejects_deleted_committed_file(self) -> None:
        (self.pack / "identity" / "people" / "example-person.md").unlink()
        self.assertIn("file_missing", self.rules())

    def test_anchor_rejects_valid_prefix_rollback(self) -> None:
        (self.pack / "changes" / f"{self.expected_head}.md").unlink()
        (self.pack / "judgment" / "rules" / "example-rule.md").unlink()
        self.assertIn("head_mismatch", self.rules())


if __name__ == "__main__":
    unittest.main()
