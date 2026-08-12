import shutil
import tempfile
import unittest
from pathlib import Path

from opff.validate import validate_pack


class ModelReferenceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        source = Path(__file__).resolve().parents[1] / "examples" / "minimal"
        self.pack = Path(self.tempdir.name) / "pack"
        shutil.copytree(source, self.pack)

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def rules(self) -> set[str]:
        return {
            problem.rule
            for report in validate_pack(self.pack, strict=True)
            for problem in report.errors
        }

    def test_agreement_payer_must_be_legal_entity(self) -> None:
        path = self.pack / "agreements" / "storage-unit.md"
        text = path.read_text(encoding="utf-8").replace(
            "payer: opff:demo:legal-entity:family-services",
            "payer: opff:demo:vendor:heb",
        )
        path.write_text(text, encoding="utf-8")
        self.assertIn("payer_kind", self.rules())

    def test_decision_subject_must_exist(self) -> None:
        path = self.pack / "decisions" / "cancel-storage.md"
        text = path.read_text(encoding="utf-8").replace(
            "opff:demo:agreement:storage-unit",
            "opff:demo:agreement:missing",
        )
        path.write_text(text, encoding="utf-8")
        self.assertIn("subjects_ref", self.rules())

    def test_todo_requires_concrete_next_action(self) -> None:
        path = self.pack / "todos" / "review-storage-renewal.md"
        text = path.read_text(encoding="utf-8").replace(
            'next_action: "No further action; cancellation decision and outcome are recorded."\n',
            "",
        )
        path.write_text(text, encoding="utf-8")
        self.assertIn("next_action", self.rules())

    def test_answer_requires_question_link(self) -> None:
        path = self.pack / "interview_turns" / "storage-a001.md"
        text = path.read_text(encoding="utf-8").replace(
            "responds_to: opff:demo:interview-turn:storage-q001\n",
            "",
        )
        path.write_text(text, encoding="utf-8")
        self.assertIn("responds_to", self.rules())

    def test_interview_turn_sequence_is_unique(self) -> None:
        path = self.pack / "interview_turns" / "storage-a001.md"
        text = path.read_text(encoding="utf-8").replace("sequence: 2\n", "sequence: 1\n")
        path.write_text(text, encoding="utf-8")
        self.assertIn("sequence_duplicate", self.rules())

    def test_external_record_snapshot_hash_is_verified(self) -> None:
        path = self.pack / "external_records" / "fictional-storage-task.md"
        path.write_text(path.read_text(encoding="utf-8") + "tampered\n", encoding="utf-8")
        self.assertIn("snapshot_sha256", self.rules())

    def test_vendor_account_owner_must_be_legal_entity(self) -> None:
        path = self.pack / "vendor_accounts" / "example-storage-family.md"
        text = path.read_text(encoding="utf-8").replace(
            "owner: opff:demo:legal-entity:family-services",
            "owner: opff:demo:vendor:heb",
        )
        path.write_text(text, encoding="utf-8")
        self.assertIn("owner_kind", self.rules())

    def test_invoice_line_item_must_reference_product(self) -> None:
        path = self.pack / "invoices" / "example-storage-2026-07.md"
        text = path.read_text(encoding="utf-8").replace(
            "product: opff:demo:product:storage-unit-small",
            "product: opff:demo:vendor:example-storage",
        )
        path.write_text(text, encoding="utf-8")
        self.assertIn("line_item_product_kind", self.rules())

    def test_invoice_total_must_reconcile(self) -> None:
        path = self.pack / "invoices" / "example-storage-2026-07.md"
        text = path.read_text(encoding="utf-8").replace(
            "total: {value: 25.00, currency: USD}",
            "total: {value: 30.00, currency: USD}",
        )
        path.write_text(text, encoding="utf-8")
        self.assertIn("invoice_total", self.rules())

    def test_superseding_invoice_keeps_source_identity(self) -> None:
        source = self.pack / "invoices" / "example-storage-2026-07.md"
        revision = self.pack / "invoices" / "example-storage-2026-07-revision.md"
        text = source.read_text(encoding="utf-8").replace(
            "opff_id: opff:demo:invoice:example-storage-2026-07\n",
            "opff_id: opff:demo:invoice:example-storage-2026-07-revision\n"
            "supersedes: opff:demo:invoice:example-storage-2026-07\n",
        ).replace("invoice_id: inv_fixture_2026_07", "invoice_id: changed_invoice_id")
        revision.write_text(text, encoding="utf-8")
        self.assertIn("invoice_source_changed", self.rules())

    def test_source_invoice_needs_one_unsuperseded_root(self) -> None:
        source = self.pack / "invoices" / "example-storage-2026-07.md"
        duplicate = self.pack / "invoices" / "example-storage-2026-07-duplicate.md"
        text = source.read_text(encoding="utf-8").replace(
            "opff_id: opff:demo:invoice:example-storage-2026-07",
            "opff_id: opff:demo:invoice:example-storage-2026-07-duplicate",
        )
        duplicate.write_text(text, encoding="utf-8")
        self.assertIn("invoice_source_duplicate", self.rules())

    def test_transaction_causal_link_requires_attribution(self) -> None:
        path = self.pack / "transactions" / "example-storage-2026-07.md"
        text = path.read_text(encoding="utf-8")
        start = text.index("attribution:\n")
        end = text.index("merchant:", start)
        path.write_text(text[:start] + text[end:], encoding="utf-8")
        self.assertIn("attribution", self.rules())

    def test_invoice_match_must_cite_linked_invoice(self) -> None:
        path = self.pack / "transactions" / "example-storage-2026-07.md"
        text = path.read_text(encoding="utf-8").replace(
            "    - opff:demo:invoice:example-storage-2026-07",
            "    - opff:demo:vendor:example-storage",
        )
        path.write_text(text, encoding="utf-8")
        self.assertIn("attribution.invoice_evidence", self.rules())


if __name__ == "__main__":
    unittest.main()
