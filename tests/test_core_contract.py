"""Anonymized valid and adversarial proofs for opff-vnext-core-1."""

from __future__ import annotations

import base64
import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import opff.commit as commit_module
from opff.change_chain import validate_change_chain
from opff.commit import commit_change, recover_interrupted_commit
from opff.projection import boot_snapshot, build_projection, query_projection
from opff.revision import validate_revision_pack
from opff.transfer import build_transfer_manifest, validate_transfer_envelope
from opff.validate import parse_frontmatter


class CoreContractTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.pack = Path(self.tempdir.name) / "pack"
        (self.pack / "changes").mkdir(parents=True)
        self.head: str | None = None
        self._build_valid_pack()

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def _record(
        self,
        path: str,
        *,
        kind: str,
        opff_id: str,
        revision: str,
        record_class: str,
        actor: str,
        fields: str,
        supersedes: str | None = None,
        body: str | None = None,
    ) -> str:
        target = self.pack / path
        target.parent.mkdir(parents=True, exist_ok=True)
        supersedes_line = f"supersedes: {supersedes}\n" if supersedes else ""
        body = body or f"# Fixture {kind}\n\nThis record is fictional and contains no personal financial data.\n"
        if not body.endswith("\n"):
            body += "\n"
        text = f'''---
okf_version: "0.2"
opff_version: "NEXT"
profile: opff
kind: {kind}
opff_id: {opff_id}
revision: {revision}
record_class: {record_class}
recorded_at: 2026-08-10T12:00:00Z
recorded_by: {actor}
title: "Fixture {kind}"
{supersedes_line}{fields.strip()}
---

{body}'''
        target.write_text(text, encoding="utf-8")
        return path

    def _commit(
        self,
        actor: str,
        writer_role: str,
        paths: list[str],
        *,
        committed_by: str = "job:fixture-writer",
    ) -> str:
        previous = self.head or "null"
        adds: list[str] = []
        for relative in paths:
            path = self.pack / relative
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            fm = parse_frontmatter(path.read_text(encoding="utf-8"))
            adds.extend(
                [
                    f"  - path: {relative}",
                    f"    sha256: {digest}",
                    f"    ref: {fm['opff_id']}@{fm['revision']}",
                ]
            )
        body = f'''---
change_version: 1
previous_change: {previous}
actor: {actor}
writer_role: {writer_role}
committed_by: {committed_by}
recorded_at: 2026-08-10T12:00:00Z
purpose: "Anonymized core-contract canary"
adds:
{chr(10).join(adds)}
checks:
  core_contract: passed
---

# Core contract change
'''
        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
        (self.pack / "changes" / f"{digest}.md").write_text(body, encoding="utf-8")
        self.head = digest
        return digest

    def _proposal(self, path: str, **record: str) -> dict[str, str]:
        relative = self._record(path, **record)
        target = self.pack / relative
        content = target.read_text(encoding="utf-8")
        target.unlink()
        return {"path": relative, "content": content}

    def _anchor(self) -> Path:
        assert self.head is not None
        path = Path(self.tempdir.name) / "fixture.expected-head"
        path.write_text(f"{self.head}\n", encoding="ascii")
        return path

    def _build_valid_pack(self) -> None:
        human_paths = [
            self._record(
                "index.md",
                kind="household",
                opff_id="opff:fixture:household",
                revision="r001",
                record_class="source",
                actor="human:fixture",
                fields='''status: bootstrap
members:
  - opff:fixture:person:owner
contracts:
  - opff-vnext-core-1
canonical_writer: job:fixture-writer''',
            ),
            self._record(
                "identity/people/owner.md",
                kind="person",
                opff_id="opff:fixture:person:owner",
                revision="r002",
                record_class="source",
                actor="human:fixture",
                fields='''name:
  display: "Example Owner"
  given: "Example"
  family: "Owner"
status: active
addresses:
  - opff:fixture:address:home''',
            ),
            self._record(
                "identity/addresses/home.md",
                kind="address",
                opff_id="opff:fixture:address:home",
                revision="r003",
                record_class="source",
                actor="human:fixture",
                fields='''address_kind: residence
subjects:
  - opff:fixture:person:owner
  - opff:fixture:legal-entity:example
lines:
  - "100 Example Street"
locality: "Example City"
region: TX
postal_code: "70000"
country: US
valid_from: 2026-01-01
sensitivity: restricted''',
            ),
            self._record(
                "identity/legal_entities/example.md",
                kind="legal_entity",
                opff_id="opff:fixture:legal-entity:example",
                revision="r004",
                record_class="source",
                actor="human:fixture",
                fields='''registered_name: "Example Services LLC"
legal_form: llc
status: active
jurisdiction: {country: US, region: TX}
registration: {authority: "Example Secretary", identifier: "fixture-001", scheme: local}
formed_at: 2025-01-01
registered_address: opff:fixture:address:home''',
            ),
            self._record(
                "identity/ownership_interests/example.md",
                kind="ownership_interest",
                opff_id="opff:fixture:ownership:example",
                revision="r005",
                record_class="source",
                actor="human:fixture",
                fields='''owner: opff:fixture:person:owner
owned: opff:fixture:legal-entity:example
interest_kind: direct
percentage: "100.00"
effective_from: 2025-01-01
evidence:
  - opff:fixture:legal-entity:example@r004''',
            ),
            self._record(
                "counterparties/vendors/example.md",
                kind="vendor",
                opff_id="opff:fixture:vendor:example",
                revision="r006",
                record_class="source",
                actor="human:fixture",
                fields='''canonical_name: "Example Storage"
status: active
aliases:
  - "EXAMPLE STORAGE 001"''',
            ),
            self._record(
                "counterparties/vendor_accounts/example-owner.md",
                kind="vendor_account",
                opff_id="opff:fixture:vendor-account:example-owner",
                revision="r027",
                record_class="source",
                actor="human:fixture",
                fields='''vendor: opff:fixture:vendor:example
owner: opff:fixture:person:owner
status: active
account_locator: "fixture-customer-1"
evidence:
  - opff:fixture:vendor:example@r006''',
            ),
            self._record(
                "counterparties/products/storage-unit.md",
                kind="product",
                opff_id="opff:fixture:product:storage-unit",
                revision="r028",
                record_class="source",
                actor="human:fixture",
                fields='''vendor: opff:fixture:vendor:example
name: "Example storage unit"
status: active
billing_model: recurring
evidence:
  - opff:fixture:vendor:example@r006''',
            ),
            self._record(
                "obligations/agreements/storage.md",
                kind="agreement",
                opff_id="opff:fixture:agreement:storage",
                revision="r007",
                record_class="source",
                actor="human:fixture",
                fields='''agreement_kind: lease
status: active
payer: opff:fixture:person:owner
vendor: opff:fixture:vendor:example
vendor_account: opff:fixture:vendor-account:example-owner
products:
  - opff:fixture:product:storage-unit
started_at: 2026-01-01
expected_amount: {value: "25.00", currency: USD}
interval: monthly
evidence:
  - opff:fixture:vendor:example@r006''',
            ),
            self._record(
                "obligations/obligations/storage-payment.md",
                kind="obligation",
                opff_id="opff:fixture:obligation:storage-payment",
                revision="r008",
                record_class="source",
                actor="human:fixture",
                fields='''agreement: opff:fixture:agreement:storage
obligor: opff:fixture:person:owner
obligee: opff:fixture:vendor:example
obligation_kind: payment
status: due
due_at: 2026-08-15
amount: {value: "25.00", currency: USD}
period: {start: 2026-08-01, end: 2026-08-31}
evidence:
  - opff:fixture:agreement:storage@r007''',
            ),
            self._record(
                "management/interview_responses/storage.md",
                kind="interview_response",
                opff_id="opff:fixture:interview-response:storage",
                revision="r009",
                record_class="management",
                actor="human:fixture",
                fields='''interview_id: storage-review
question_id: storage-needed
question_text: "Is this storage unit still needed?"
subject: opff:fixture:agreement:storage
respondent: human:fixture
recorder: agent:fixture
status: completed
answered_at: 2026-08-10T12:00:00Z
valid_from: 2026-08-10
stale_after: 2026-11-10
answer: {type: string, value: "Needed temporarily"}
sensitivity: personal''',
            ),
            self._record(
                "management/interviews/storage-review.md",
                kind="interview",
                opff_id="opff:fixture:interview:storage-review",
                revision="r017",
                record_class="management",
                actor="human:fixture",
                fields='''status: open
purpose: "Preserve a durable storage review"
scope: "Current need and exit timing"
respondent: human:fixture
interviewer: agent:fixture
consent_status: granted
reuse_policy: durable_restricted
subjects:
  - opff:fixture:agreement:storage''',
            ),
            self._record(
                "management/decisions/review-storage.md",
                kind="decision",
                opff_id="opff:fixture:decision:review-storage",
                revision="r024",
                record_class="management",
                actor="human:fixture",
                fields='''status: proposed
action: review
subjects:
  - opff:fixture:agreement:storage
reason: "Confirm whether the unit is still needed."
evidence:
  - opff:fixture:agreement:storage@r007''',
            ),
            self._record(
                "management/todos/review-storage.md",
                kind="todo",
                opff_id="opff:fixture:todo:review-storage",
                revision="r025",
                record_class="management",
                actor="human:fixture",
                fields='''status: open
priority: high
reason: "The proposed storage review needs a concrete follow-up."
next_action: "Answer the open interview question."
assigned_to: human:fixture
subjects:
  - opff:fixture:decision:review-storage
evidence:
  - opff:fixture:agreement:storage@r007''',
            ),
        ]
        self._commit("human:fixture", "human", human_paths)

        question_path = self._record(
            "management/interview_turns/storage-q1.md",
            kind="interview_turn",
            opff_id="opff:fixture:interview-turn:storage-q1",
            revision="r018",
            record_class="management",
            actor="agent:fixture",
            fields='''interview: opff:fixture:interview:storage-review
sequence: 1
turn_kind: question
actor: agent:fixture
content: "Is the storage unit still needed?"
sensitivity: restricted
targets:
  - agreement.status''',
        )
        self._commit("agent:fixture", "judgment", [question_path])

        answer_path = self._record(
            "management/interview_turns/storage-a1.md",
            kind="interview_turn",
            opff_id="opff:fixture:interview-turn:storage-a1",
            revision="r019",
            record_class="management",
            actor="human:fixture",
            fields='''interview: opff:fixture:interview:storage-review
sequence: 2
turn_kind: answer
actor: human:fixture
content: "Needed temporarily"
responds_to: opff:fixture:interview-turn:storage-q1@r018
valid_from: 2026-08-10
sensitivity: restricted
claims:
  - "The storage unit is needed temporarily."''',
        )
        self._commit("human:fixture", "human", [answer_path])

        external_body = "Fictional source snapshot.\n"
        import_paths = [
            self._record(
                "provenance/external_records/source-snapshot.md",
                kind="external_record",
                opff_id="opff:fixture:external-record:source-snapshot",
                revision="r020",
                record_class="source",
                actor="job:dally",
                fields=f'''source_system: fixture
external_id: fixture-source-1
record_type: document
source_status: captured
captured_at: 2026-08-10
snapshot_sha256: "{hashlib.sha256(external_body.encode("utf-8")).hexdigest()}"''',
                body=external_body,
            ),
            self._record(
                "obligations/invoices/storage-2026-08.md",
                kind="invoice",
                opff_id="opff:fixture:invoice:storage-2026-08",
                revision="r029",
                record_class="source",
                actor="job:dally",
                fields='''status: paid
vendor: opff:fixture:vendor:example
vendor_account: opff:fixture:vendor-account:example-owner
payer: opff:fixture:person:owner
agreement: opff:fixture:agreement:storage
issued_at: 2026-08-01
billing_period: {start: 2026-08-01, end: 2026-08-31}
source: {provider: fixture-storage, invoice_id: invoice-2026-08}
line_items:
  - description: "August storage"
    product: opff:fixture:product:storage-unit
    amount: {value: "25.00", currency: USD}
tax: {value: "0.00", currency: USD}
credits: {value: "0.00", currency: USD}
total: {value: "25.00", currency: USD}
evidence:
  - opff:fixture:agreement:storage@r007''',
            ),
            self._record(
                "obligations/entitlements/storage-unit.md",
                kind="entitlement",
                opff_id="opff:fixture:entitlement:storage-unit",
                revision="r030",
                record_class="source",
                actor="job:dally",
                fields='''status: active
agreement: opff:fixture:agreement:storage
vendor_account: opff:fixture:vendor-account:example-owner
product: opff:fixture:product:storage-unit
beneficiary: opff:fixture:person:owner
features:
  - "Access to the fixture storage unit"
evidence:
  - opff:fixture:agreement:storage@r007''',
            ),
            self._record(
                "provenance/source_connections/bank.md",
                kind="source_connection",
                opff_id="opff:fixture:source-connection:bank",
                revision="r010",
                record_class="source",
                actor="job:dally",
                fields='''provider: plaid
status: active
products:
  - transactions
credential_locator: credential:fixture:bank
sync_state_locator: state:fixture:bank
consent:
  status: granted
  permissions:
    - transactions
  valid_from: 2026-01-01
  valid_until: 2027-01-01
coverage:
  - resource: transactions
    requested_from: 2026-01-01
    requested_through: 2026-08-10
    observed_from: 2026-01-01
    observed_through: 2026-08-10
    status: complete
    limitations: []
last_collected_at: 2026-08-10T12:00:00Z
stale_after: 2026-08-11T12:00:00Z''',
            ),
            self._record(
                "resources/accounts/checking.md",
                kind="account",
                opff_id="opff:fixture:account:checking",
                revision="r011",
                record_class="source",
                actor="job:dally",
                fields='''account_class: asset
status: open
owner: opff:fixture:person:owner
currency: USD
source_connection: opff:fixture:source-connection:bank
source: {provider: plaid, account_id: account-fixture-1}
mask: "0001"''',
            ),
            self._record(
                "resources/accounts/storage-expense.md",
                kind="account",
                opff_id="opff:fixture:account:storage-expense",
                revision="r012",
                record_class="source",
                actor="job:dally",
                fields='''account_class: expense
status: open
owner: opff:fixture:person:owner
currency: USD''',
            ),
            self._record(
                "cash_flow/transactions/storage.md",
                kind="transaction_observation",
                opff_id="opff:fixture:transaction:storage",
                revision="r013",
                record_class="source",
                actor="job:dally",
                fields='''account: opff:fixture:account:checking
source_connection: opff:fixture:source-connection:bank
source:
  provider: plaid
  transaction_id: transaction-fixture-1
  account_id: account-fixture-1
state: posted
effective_at: 2026-08-05
observed_at: 2026-08-10T12:00:00Z
amount: {value: "-25.00", currency: USD}
description_raw: "EXAMPLE STORAGE 001"''',
            ),
            self._record(
                "provenance/collection_receipts/transactions.md",
                kind="collection_receipt",
                opff_id="opff:fixture:collection:transactions",
                revision="r014",
                record_class="operation",
                actor="job:dally",
                fields='''collector: job:dally
scope: "Fixture transaction history from 2026-01-01 through 2026-08-10"
started_at: 2026-08-10T11:59:00Z
finished_at: 2026-08-10T12:00:00Z
surfaces:
  - id: bank-transactions
    source_connection: opff:fixture:source-connection:bank
    status: complete
    observed_count: 1
    produced:
      - opff:fixture:transaction:storage@r013
    limitations: []
overall_status: complete''',
            ),
        ]
        self._commit("job:dally", "import", import_paths)

        judgment_paths = [
            self._record(
                "judgment/transaction_judgments/storage.md",
                kind="transaction_judgment",
                opff_id="opff:fixture:transaction-judgment:storage",
                revision="r015",
                record_class="judgment",
                actor="job:tally",
                fields='''transaction: opff:fixture:transaction:storage@r013
review_status: reconciled
vendor: opff:fixture:vendor:example
vendor_account: opff:fixture:vendor-account:example-owner
product: opff:fixture:product:storage-unit
agreement: opff:fixture:agreement:storage
invoice: opff:fixture:invoice:storage-2026-08
for_entity: opff:fixture:person:owner
confidence: "1.00"
rationale: "Matched to the confirmed storage agreement."
decided_at: 2026-08-10T12:05:00Z
decided_by: human:fixture
evidence:
  - opff:fixture:transaction:storage@r013
  - opff:fixture:agreement:storage@r007''',
            ),
            self._record(
                "judgment/journal_entries/storage.md",
                kind="journal_entry",
                opff_id="opff:fixture:journal-entry:storage",
                revision="r016",
                record_class="judgment",
                actor="job:tally",
                fields='''effective_at: 2026-08-05
source_observations:
  - opff:fixture:transaction:storage@r013
postings:
  - account: opff:fixture:account:checking
    amount: {value: "-25.00", currency: USD}
  - account: opff:fixture:account:storage-expense
    amount: {value: "25.00", currency: USD}''',
            ),
        ]
        self._commit("job:tally", "judgment", judgment_paths)

    def rules(self) -> set[str]:
        assert self.head is not None
        return {
            problem.rule
            for problem in validate_revision_pack(self.pack, expected_head=self.head).errors
        }

    def test_valid_core_contract_passes(self) -> None:
        assert self.head is not None
        report = validate_revision_pack(self.pack, expected_head=self.head)
        self.assertEqual(report.errors, [])
        self.assertEqual(len(report.active_projection), 26)

    def test_projection_rebuild_is_deterministic_and_bounded(self) -> None:
        assert self.head is not None
        as_of = datetime(2026, 8, 10, 13, tzinfo=timezone.utc)
        first = build_projection(self.pack, expected_head=self.head, as_of=as_of)
        second = build_projection(self.pack, expected_head=self.head, as_of=as_of)
        self.assertEqual(first.errors, [])
        self.assertIsNotNone(first.projection)
        self.assertIsNotNone(second.projection)
        assert first.projection is not None and second.projection is not None
        self.assertEqual(
            json.dumps(boot_snapshot(first.projection), sort_keys=True),
            json.dumps(boot_snapshot(second.projection), sort_keys=True),
        )
        identity = query_projection(first.projection, "identity", limit=2)
        self.assertEqual(identity["total"], 5)
        self.assertEqual(len(identity["items"]), 2)
        self.assertTrue(identity["truncated"])
        changes = query_projection(first.projection, "recent_changes")
        self.assertEqual(changes["total"], 2)
        open_work = query_projection(first.projection, "open_work")
        open_ids = {item["opff_id"] for item in open_work["items"]}
        self.assertIn("opff:fixture:interview:storage-review", open_ids)
        self.assertIn("opff:fixture:decision:review-storage", open_ids)
        self.assertIn("opff:fixture:todo:review-storage", open_ids)
        self.assertNotIn("opff:fixture:interview-turn:storage-q1", open_ids)

    def test_projection_marks_stale_sources_and_fails_empty_on_bad_anchor(self) -> None:
        assert self.head is not None
        report = build_projection(
            self.pack,
            expected_head=self.head,
            as_of=datetime(2026, 8, 12, tzinfo=timezone.utc),
        )
        self.assertEqual(report.errors, [])
        assert report.projection is not None
        sources = query_projection(report.projection, "sources")
        connection = next(
            item for item in sources["items"] if item["kind"] == "source_connection"
        )
        self.assertEqual(connection["freshness"], "stale")

        rejected = build_projection(self.pack, expected_head="0" * 64)
        self.assertIsNone(rejected.projection)
        self.assertIn("chain_head_mismatch", {problem.rule for problem in rejected.errors})

    def test_atlas_projection_is_derived_bounded_and_fail_closed(self) -> None:
        path = self._record(
            "resources/accounts/example-entity.md",
            kind="account",
            opff_id="opff:fixture:account:example-entity",
            revision="r031",
            record_class="source",
            actor="job:dally",
            fields='''account_class: asset
status: open
owner: opff:fixture:legal-entity:example
currency: USD''',
        )
        self._commit("job:dally", "import", [path])
        assert self.head is not None
        as_of = datetime(2026, 8, 10, 13, tzinfo=timezone.utc)

        first = build_projection(self.pack, expected_head=self.head, as_of=as_of)
        second = build_projection(self.pack, expected_head=self.head, as_of=as_of)
        self.assertEqual(first.errors, [])
        self.assertEqual(second.errors, [])
        assert first.projection is not None and second.projection is not None
        first_atlas = query_projection(first.projection, "atlas", limit=1)
        second_atlas = query_projection(second.projection, "atlas", limit=1)

        self.assertEqual(
            json.dumps(first_atlas, sort_keys=True),
            json.dumps(second_atlas, sort_keys=True),
        )
        self.assertEqual(first_atlas["schema"], "opff-atlas-projection-1")
        self.assertEqual(first_atlas["authority"], "derived_read_only")
        self.assertFalse(first_atlas["write_target"])
        self.assertEqual(first_atlas["systems"]["total"], 2)
        self.assertEqual(len(first_atlas["systems"]["items"]), 1)
        self.assertTrue(first_atlas["systems"]["truncated"])
        self.assertEqual(first_atlas["moons"]["total"], 1)
        moon = first_atlas["moons"]["items"][0]
        self.assertEqual(moon["opff_id"], "opff:fixture:agreement:storage")
        self.assertEqual(moon["revision"], "r007")
        self.assertEqual(moon["display_monthly_amount"], {"value": "25.00", "currency": "USD"})
        self.assertNotIn("sol", moon)
        self.assertIn("category record kind", first_atlas["unavailable"]["planets"])
        for surface in ("systems", "moons"):
            for item in first_atlas[surface]["items"]:
                self.assertIn("opff_id", item)
                self.assertIn("revision", item)

        rejected = build_projection(self.pack, expected_head="0" * 64, as_of=as_of)
        self.assertIsNone(rejected.projection)
        self.assertIn("chain_head_mismatch", {problem.rule for problem in rejected.errors})

        partial_pack = Path(__file__).parents[1] / "examples" / "vnext-change-chain"
        partial_head = (Path(__file__).parents[1] / "examples" / "vnext-change-chain.expected-head").read_text(
            encoding="ascii"
        ).strip()
        partial = build_projection(partial_pack, expected_head=partial_head, as_of=as_of)
        self.assertEqual(partial.errors, [])
        assert partial.projection is not None
        with self.assertRaisesRegex(ValueError, "atlas projection requires opff-vnext-core-1"):
            query_projection(partial.projection, "atlas")

    def test_unanswered_interview_question_survives_in_open_work(self) -> None:
        path = self._record(
            "management/interview_turns/storage-q2.md",
            kind="interview_turn",
            opff_id="opff:fixture:interview-turn:storage-q2",
            revision="r021",
            record_class="management",
            actor="agent:fixture",
            fields='''interview: opff:fixture:interview:storage-review
sequence: 3
turn_kind: question
actor: agent:fixture
content: "What is the target exit date?"
sensitivity: restricted''',
        )
        self._commit("agent:fixture", "judgment", [path])
        assert self.head is not None
        report = build_projection(self.pack, expected_head=self.head)
        self.assertEqual(report.errors, [])
        assert report.projection is not None
        open_work = query_projection(report.projection, "open_work")
        self.assertIn(
            "opff:fixture:interview-turn:storage-q2",
            {item["opff_id"] for item in open_work["items"]},
        )

    def test_approved_decision_is_not_open_without_inventing_execution(self) -> None:
        path = self._record(
            "management/decisions/review-storage-approved.md",
            kind="decision",
            opff_id="opff:fixture:decision:review-storage",
            revision="r026",
            record_class="management",
            actor="human:fixture",
            supersedes="opff:fixture:decision:review-storage@r024",
            fields='''status: approved
action: review
subjects:
  - opff:fixture:agreement:storage
reason: "The review is approved; follow-up remains a separate TODO."
decided_at: 2026-08-10
decided_by: human:fixture
evidence:
  - opff:fixture:agreement:storage@r007''',
        )
        self._commit("human:fixture", "human", [path])
        assert self.head is not None
        report = build_projection(self.pack, expected_head=self.head)
        self.assertEqual(report.errors, [])
        assert report.projection is not None
        open_ids = {
            item["opff_id"]
            for item in query_projection(report.projection, "open_work")["items"]
        }
        self.assertNotIn("opff:fixture:decision:review-storage", open_ids)
        self.assertIn("opff:fixture:todo:review-storage", open_ids)

    def test_interview_answer_must_pin_earlier_question(self) -> None:
        path = self._record(
            "management/interview_turns/storage-a2.md",
            kind="interview_turn",
            opff_id="opff:fixture:interview-turn:storage-a2",
            revision="r022",
            record_class="management",
            actor="human:fixture",
            fields='''interview: opff:fixture:interview:storage-review
sequence: 3
turn_kind: answer
actor: human:fixture
content: "No date yet"
responds_to: opff:fixture:interview-turn:storage-q1
valid_from: 2026-08-10
sensitivity: restricted''',
        )
        self._commit("human:fixture", "human", [path])
        self.assertIn("responds_to_pin", self.rules())

    def test_base64_external_record_cannot_hide_a_secret(self) -> None:
        source = b"password: fixture-secret\n"
        body = base64.b64encode(source).decode("ascii") + "\n"
        path = self._record(
            "provenance/external_records/encoded-source.md",
            kind="external_record",
            opff_id="opff:fixture:external-record:encoded-source",
            revision="r023",
            record_class="source",
            actor="job:dally",
            fields=f'''source_system: fixture
external_id: encoded-source
record_type: opff_document
source_status: captured
captured_at: 2026-08-10
snapshot_sha256: "{hashlib.sha256(body.encode("utf-8")).hexdigest()}"
content_encoding: base64
source_path: pack/source.md
source_sha256: "{hashlib.sha256(source).hexdigest()}"''',
            body=body,
        )
        self._commit("job:dally", "import", [path])
        self.assertIn("secrets", self.rules())

    def test_source_observation_rejects_judgment_fields(self) -> None:
        path = self._record(
            "cash_flow/transactions/storage-r2.md",
            kind="transaction_observation",
            opff_id="opff:fixture:transaction:storage",
            revision="r017",
            record_class="source",
            actor="job:dally",
            supersedes="opff:fixture:transaction:storage@r013",
            fields='''account: opff:fixture:account:checking
source_connection: opff:fixture:source-connection:bank
source: {provider: plaid, transaction_id: transaction-fixture-1, account_id: account-fixture-1}
state: posted
effective_at: 2026-08-05
observed_at: 2026-08-10T13:00:00Z
amount: {value: "-25.00", currency: USD}
description_raw: "EXAMPLE STORAGE 001"
category: opff:fixture:category:storage''',
        )
        self._commit("job:dally", "import", [path])
        self.assertIn("source_judgment_boundary", self.rules())

    def test_judgment_writer_cannot_add_source_record(self) -> None:
        path = self._record(
            "resources/accounts/unauthorized.md",
            kind="account",
            opff_id="opff:fixture:account:unauthorized",
            revision="r018",
            record_class="source",
            actor="job:tally",
            fields='''account_class: asset
status: open
owner: opff:fixture:person:owner
currency: USD''',
        )
        self._commit("job:tally", "judgment", [path])
        self.assertIn("writer_acl", self.rules())

    def test_noncanonical_committer_is_rejected(self) -> None:
        path = self._record(
            "identity/people/other.md",
            kind="person",
            opff_id="opff:fixture:person:other",
            revision="r018b",
            record_class="source",
            actor="human:fixture",
            fields='''name:
  display: "Other Example"
status: active''',
        )
        self._commit(
            "human:fixture",
            "human",
            [path],
            committed_by="job:unauthorized-writer",
        )
        self.assertIn("canonical_committer", self.rules())

    def test_exact_money_rejects_unquoted_decimal(self) -> None:
        path = self._record(
            "cash_flow/transactions/unquoted.md",
            kind="transaction_observation",
            opff_id="opff:fixture:transaction:unquoted",
            revision="r018c",
            record_class="source",
            actor="job:dally",
            fields='''account: opff:fixture:account:checking
source_connection: opff:fixture:source-connection:bank
source: {provider: plaid, transaction_id: transaction-unquoted}
state: posted
effective_at: 2026-08-06
observed_at: 2026-08-10T13:00:00Z
amount: {value: -1.25, currency: USD}
description_raw: "UNQUOTED MONEY"''',
        )
        self._commit("job:dally", "import", [path])
        self.assertIn("amount.value", self.rules())

    def test_invoice_total_must_reconcile_exactly(self) -> None:
        path = self._record(
            "obligations/invoices/storage-2026-08-r2.md",
            kind="invoice",
            opff_id="opff:fixture:invoice:storage-2026-08",
            revision="r031",
            record_class="source",
            actor="job:dally",
            supersedes="opff:fixture:invoice:storage-2026-08@r029",
            fields='''status: paid
vendor: opff:fixture:vendor:example
vendor_account: opff:fixture:vendor-account:example-owner
payer: opff:fixture:person:owner
agreement: opff:fixture:agreement:storage
issued_at: 2026-08-01
billing_period: {start: 2026-08-01, end: 2026-08-31}
source: {provider: fixture-storage, invoice_id: invoice-2026-08}
line_items:
  - description: "August storage"
    product: opff:fixture:product:storage-unit
    amount: {value: "25.00", currency: USD}
tax: {value: "0.00", currency: USD}
credits: {value: "0.00", currency: USD}
total: {value: "24.99", currency: USD}
evidence:
  - opff:fixture:agreement:storage@r007''',
        )
        self._commit("job:dally", "import", [path])
        self.assertIn("invoice_total", self.rules())

    def test_journal_must_balance_exactly(self) -> None:
        path = self._record(
            "judgment/journal_entries/unbalanced.md",
            kind="journal_entry",
            opff_id="opff:fixture:journal-entry:unbalanced",
            revision="r018d",
            record_class="judgment",
            actor="job:tally",
            fields='''effective_at: 2026-08-05
source_observations:
  - opff:fixture:transaction:storage@r013
postings:
  - account: opff:fixture:account:checking
    amount: {value: "-25.00", currency: USD}
  - account: opff:fixture:account:storage-expense
    amount: {value: "24.99", currency: USD}''',
        )
        self._commit("job:tally", "judgment", [path])
        self.assertIn("postings_balance", self.rules())

    def test_complete_coverage_cannot_omit_a_product(self) -> None:
        path = self._record(
            "provenance/source_connections/incomplete.md",
            kind="source_connection",
            opff_id="opff:fixture:source-connection:incomplete",
            revision="r019",
            record_class="source",
            actor="job:dally",
            fields='''provider: plaid
status: active
products:
  - transactions
  - liabilities
credential_locator: credential:fixture:incomplete
consent:
  status: granted
  permissions:
    - transactions
coverage:
  - resource: transactions
    requested_from: 2026-01-01
    requested_through: 2026-08-10
    observed_from: 2026-01-01
    observed_through: 2026-08-10
    status: complete
    limitations: []
last_collected_at: 2026-08-10T12:00:00Z
stale_after: 2026-08-11T12:00:00Z''',
        )
        self._commit("job:dally", "import", [path])
        self.assertIn("coverage.products", self.rules())

    def test_transaction_revision_cannot_change_provider_identity(self) -> None:
        path = self._record(
            "cash_flow/transactions/storage-bad-id.md",
            kind="transaction_observation",
            opff_id="opff:fixture:transaction:storage",
            revision="r020",
            record_class="source",
            actor="job:dally",
            supersedes="opff:fixture:transaction:storage@r013",
            fields='''account: opff:fixture:account:checking
source_connection: opff:fixture:source-connection:bank
source: {provider: plaid, transaction_id: changed-id, account_id: account-fixture-1}
state: posted
effective_at: 2026-08-05
observed_at: 2026-08-10T13:00:00Z
amount: {value: "-25.00", currency: USD}
description_raw: "EXAMPLE STORAGE 001"''',
        )
        self._commit("job:dally", "import", [path])
        self.assertIn("transaction_source_changed", self.rules())

    def test_collection_overall_status_is_derived(self) -> None:
        path = self._record(
            "provenance/collection_receipts/partial.md",
            kind="collection_receipt",
            opff_id="opff:fixture:collection:partial",
            revision="r021",
            record_class="operation",
            actor="job:dally",
            fields='''collector: job:dally
scope: "A deliberately partial surface"
started_at: 2026-08-10T12:00:00Z
finished_at: 2026-08-10T12:01:00Z
surfaces:
  - id: portal
    status: partial
    observed_count: 0
    produced: []
    limitations:
      - "Human login required"
overall_status: complete''',
        )
        self._commit("job:dally", "import", [path])
        self.assertIn("overall_status", self.rules())

    def test_source_projection_summarizes_large_produced_lists(self) -> None:
        path = self._record(
            "provenance/collection_receipts/partial-summary.md",
            kind="collection_receipt",
            opff_id="opff:fixture:collection:partial-summary",
            revision="r021-summary",
            record_class="operation",
            actor="job:dally",
            fields='''collector: job:dally
scope: "A bounded partial surface"
started_at: 2026-08-10T12:00:00Z
finished_at: 2026-08-10T12:01:00Z
surfaces:
  - id: portal
    status: partial
    observed_count: 1
    produced:
      - opff:fixture:transaction:storage@r013
    limitations:
      - "Human login required"
overall_status: partial''',
        )
        self._commit("job:dally", "import", [path])
        assert self.head is not None
        report = build_projection(self.pack, expected_head=self.head)
        self.assertEqual(report.errors, [])
        assert report.projection is not None
        sources = query_projection(report.projection, "sources")
        receipt = next(
            item
            for item in sources["items"]
            if item["opff_id"] == "opff:fixture:collection:partial-summary"
        )
        surface = receipt["data"]["surfaces"][0]
        self.assertEqual(surface["produced_count"], 1)
        self.assertNotIn("produced", surface)

    def test_provider_removal_is_additive_and_hides_active_object(self) -> None:
        path = self._record(
            "lifecycle_events/remove-storage-transaction.md",
            kind="lifecycle_event",
            opff_id="opff:fixture:lifecycle:remove-storage-transaction",
            revision="r022",
            record_class="operation",
            actor="job:dally",
            fields='''subject: opff:fixture:transaction:storage
expected_revision: opff:fixture:transaction:storage@r013
action: removed
cause: source_removed
source_connection: opff:fixture:source-connection:bank
reason: "Provider no longer returns this transaction."''',
        )
        original = (self.pack / "cash_flow/transactions/storage.md").read_bytes()
        self._commit("job:dally", "import", [path])
        assert self.head is not None
        report = validate_revision_pack(self.pack, expected_head=self.head)
        self.assertEqual(report.errors, [])
        self.assertNotIn("opff:fixture:transaction:storage", report.active_projection)
        self.assertEqual((self.pack / "cash_flow/transactions/storage.md").read_bytes(), original)

    def test_import_cannot_remove_a_judgment(self) -> None:
        path = self._record(
            "lifecycle_events/remove-judgment.md",
            kind="lifecycle_event",
            opff_id="opff:fixture:lifecycle:remove-judgment",
            revision="r023",
            record_class="operation",
            actor="job:dally",
            fields='''subject: opff:fixture:transaction-judgment:storage
expected_revision: opff:fixture:transaction-judgment:storage@r015
action: removed
cause: source_removed
source_connection: opff:fixture:source-connection:bank
reason: "Unauthorized import removal."''',
        )
        self._commit("job:dally", "import", [path])
        self.assertIn("import_lifecycle_acl", self.rules())

    def _judgment_revision_proposal(self, revision: str = "r024") -> dict[str, str]:
        return self._proposal(
            "judgment/transaction_judgments/storage-r2.md",
            kind="transaction_judgment",
            opff_id="opff:fixture:transaction-judgment:storage",
            revision=revision,
            record_class="judgment",
            actor="job:tally",
            supersedes="opff:fixture:transaction-judgment:storage@r015",
            fields='''transaction: opff:fixture:transaction:storage@r013
review_status: reconciled
vendor: opff:fixture:vendor:example
confidence: "0.99"
rationale: "Reconfirmed by the canonical writer canary."
decided_at: 2026-08-10T13:00:00Z
decided_by: human:fixture
evidence:
  - opff:fixture:transaction:storage@r013
  - opff:fixture:agreement:storage@r007''',
        )

    def test_canonical_commit_advances_pack_and_host_anchor(self) -> None:
        assert self.head is not None
        anchor = self._anchor()
        request = {
            "expected_head": self.head,
            "actor": "job:tally",
            "writer_role": "judgment",
            "purpose": "Append a reviewed judgment revision",
            "records": [self._judgment_revision_proposal()],
        }
        result = commit_change(self.pack, anchor, request)
        self.assertTrue(result.committed, result.problems)
        self.assertNotEqual(result.new_head, self.head)
        self.assertEqual(anchor.read_text(encoding="ascii").strip(), result.new_head)
        report = validate_revision_pack(self.pack, expected_head=result.new_head)
        self.assertEqual(report.errors, [])
        self.assertEqual(
            report.active_projection["opff:fixture:transaction-judgment:storage"].tip_revision,
            "r024",
        )

    def test_canonical_commit_rejects_stale_expected_head_without_writing(self) -> None:
        anchor = self._anchor()
        proposal = self._judgment_revision_proposal()
        request = {
            "expected_head": "0" * 64,
            "actor": "job:tally",
            "writer_role": "judgment",
            "purpose": "Stale on purpose",
            "records": [proposal],
        }
        result = commit_change(self.pack, anchor, request)
        self.assertEqual(result.status, "conflict")
        self.assertIn("stale_head", {problem.rule for problem in result.problems})
        self.assertFalse((self.pack / proposal["path"]).exists())

    def test_canonical_commit_rejects_writer_acl_before_canonical_write(self) -> None:
        assert self.head is not None
        anchor = self._anchor()
        proposal = self._proposal(
            "resources/accounts/tally-source.md",
            kind="account",
            opff_id="opff:fixture:account:tally-source",
            revision="r025",
            record_class="source",
            actor="job:tally",
            fields='''account_class: asset
status: open
owner: opff:fixture:person:owner
currency: USD''',
        )
        result = commit_change(
            self.pack,
            anchor,
            {
                "expected_head": self.head,
                "actor": "job:tally",
                "writer_role": "judgment",
                "purpose": "Attempt a forbidden source write",
                "records": [proposal],
            },
        )
        self.assertEqual(result.status, "rejected")
        self.assertIn("writer_acl", {problem.rule for problem in result.problems})
        self.assertFalse((self.pack / proposal["path"]).exists())
        self.assertEqual(anchor.read_text(encoding="ascii").strip(), self.head)

    def test_recovery_quarantines_records_when_receipt_was_not_written(self) -> None:
        assert self.head is not None
        anchor = self._anchor()
        proposal = self._judgment_revision_proposal()
        real_write = commit_module._write_exclusive

        def fail_before_receipt(path: Path, data: bytes) -> None:
            if path.parent.name == "changes":
                raise OSError("fixture crash before receipt")
            real_write(path, data)

        with mock.patch("opff.commit._write_exclusive", side_effect=fail_before_receipt):
            result = commit_change(
                self.pack,
                anchor,
                {
                    "expected_head": self.head,
                    "actor": "job:tally",
                    "writer_role": "judgment",
                    "purpose": "Crash before receipt",
                    "records": [proposal],
                },
            )
        self.assertEqual(result.status, "interrupted")
        self.assertTrue((self.pack / proposal["path"]).exists())

        recovery = recover_interrupted_commit(self.pack, anchor)
        self.assertEqual(recovery.status, "recovered")
        self.assertFalse((self.pack / proposal["path"]).exists())
        self.assertEqual(anchor.read_text(encoding="ascii").strip(), self.head)
        report = validate_revision_pack(self.pack, expected_head=self.head)
        self.assertEqual(report.errors, [])
        quarantine = self.pack.parent / f".{self.pack.name}.opff-recovery"
        self.assertTrue(any(path.name == Path(proposal["path"]).name for path in quarantine.rglob("*.md")))

    def test_recovery_advances_anchor_when_receipt_was_written(self) -> None:
        assert self.head is not None
        anchor = self._anchor()
        proposal = self._judgment_revision_proposal()
        with mock.patch("opff.commit._atomic_write", side_effect=OSError("fixture anchor crash")):
            result = commit_change(
                self.pack,
                anchor,
                {
                    "expected_head": self.head,
                    "actor": "job:tally",
                    "writer_role": "judgment",
                    "purpose": "Crash after receipt",
                    "records": [proposal],
                },
            )
        self.assertEqual(result.status, "interrupted")
        self.assertEqual(anchor.read_text(encoding="ascii").strip(), self.head)

        recovery = recover_interrupted_commit(self.pack, anchor)
        self.assertEqual(recovery.status, "recovered")
        new_head = anchor.read_text(encoding="ascii").strip()
        self.assertNotEqual(new_head, self.head)
        self.assertEqual(validate_revision_pack(self.pack, expected_head=new_head).errors, [])

    def test_transfer_envelope_is_structurally_checked_but_not_false_green(self) -> None:
        assert self.head is not None
        chain = validate_change_chain(self.pack, expected_head=self.head)
        self.assertEqual(chain.errors, [])
        envelope = {
            "transfer_version": 1,
            "pack_id": "opff:fixture:household",
            "expected_head": self.head,
            "created_at": "2026-08-10T12:00:00Z",
            "expires_at": "2099-08-11T12:00:00Z",
            "manifest": build_transfer_manifest(chain),
            "required_contracts": ["opff-vnext-core-1"],
            "signature": {
                "algorithm": "ed25519",
                "key_id": "host-key:fixture",
                "value": base64.b64encode(bytes(64)).decode("ascii"),
            },
        }
        path = Path(self.tempdir.name) / "fixture.opff-transfer.json"
        path.write_text(json.dumps(envelope), encoding="utf-8")
        report = validate_transfer_envelope(self.pack, path)
        self.assertEqual({problem.rule for problem in report.errors}, {"signature_unverified"})
        self.assertFalse(report.ready_for_writes)

        envelope["manifest"]["file_count"] += 1
        path.write_text(json.dumps(envelope), encoding="utf-8")
        rules = {problem.rule for problem in validate_transfer_envelope(self.pack, path).errors}
        self.assertIn("manifest.file_count", rules)
        self.assertIn("signature_unverified", rules)


if __name__ == "__main__":
    unittest.main()
