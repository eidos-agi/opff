"""Focused proofs for vNext envelopes, revision graphs, and lifecycle fold."""

from __future__ import annotations

import hashlib
import shutil
import tempfile
import unittest
from pathlib import Path

from opff.change_chain import validate_change_chain
from opff.revision import validate_revision_pack


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples" / "vnext-revision-lifecycle"
EXPECTED_HEAD = (
    ROOT / "examples" / "vnext-revision-lifecycle.expected-head"
).read_text(encoding="ascii").strip()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_receipt(pack: Path, body: str) -> str:
    data = body.encode("utf-8")
    digest = hashlib.sha256(data).hexdigest()
    path = pack / "changes" / f"{digest}.md"
    path.write_bytes(data)
    return digest


class RevisionLifecycleTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.pack = Path(self.tempdir.name) / "pack"
        shutil.copytree(FIXTURE, self.pack)
        self.expected_head = EXPECTED_HEAD

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def rules(self) -> set[str]:
        return {
            problem.rule
            for problem in validate_revision_pack(
                self.pack, expected_head=self.expected_head
            ).errors
        }

    def test_fixture_folds_removal_without_deleting_bytes(self) -> None:
        report = validate_revision_pack(self.pack, expected_head=self.expected_head)
        self.assertEqual(report.errors, [])

        person_id = "opff:fixture:person:example"
        self.assertIn(person_id, report.objects)
        self.assertEqual(report.objects[person_id].lifecycle, "removed")
        self.assertNotIn(person_id, report.active_projection)

        vendor_id = "opff:fixture:vendor:example"
        self.assertIn(vendor_id, report.active_projection)
        self.assertEqual(
            report.active_projection[vendor_id].tip_revision,
            "01JRL000000000000000000003",
        )

        person_path = self.pack / "identity" / "people" / "example-person.md"
        self.assertTrue(person_path.is_file())
        chain = validate_change_chain(self.pack, expected_head=self.expected_head)
        self.assertEqual(chain.errors, [])
        self.assertIn("identity/people/example-person.md", chain.inventory)
        expected_digest, _receipt = chain.inventory["identity/people/example-person.md"]
        self.assertEqual(_sha256(person_path), expected_digest)

        original = (FIXTURE / "identity" / "people" / "example-person.md").read_bytes()
        self.assertEqual(person_path.read_bytes(), original)

    def test_stale_lifecycle_expected_revision_fails(self) -> None:
        # Commit a new vendor tip, then a lifecycle event that still pins r1.
        vendor_r3 = self.pack / "counterparties" / "vendors" / "example-vendor-r3.md"
        vendor_r3.write_text(
            """---
okf_version: "0.2"
opff_version: "NEXT"
profile: opff
kind: vendor
opff_id: opff:fixture:vendor:example
revision: 01JRL000000000000000000010
record_class: source
recorded_at: 2026-08-10T16:00:00Z
recorded_by: job:dally
title: "Example Vendor (r3)"
supersedes: opff:fixture:vendor:example@01JRL000000000000000000003
---

# Example Vendor revision 3
""",
            encoding="utf-8",
        )
        stale_event = self.pack / "lifecycle_events" / "stale-remove-vendor.md"
        stale_event.write_text(
            """---
okf_version: "0.2"
opff_version: "NEXT"
profile: opff
kind: lifecycle_event
opff_id: opff:fixture:lifecycle:stale-remove-vendor
revision: 01JRL000000000000000000011
record_class: operation
recorded_at: 2026-08-10T16:01:00Z
recorded_by: human:fixture
subject: opff:fixture:vendor:example
expected_revision: opff:fixture:vendor:example@01JRL000000000000000000002
action: removed
reason: "Stale tip on purpose."
---

# Stale removal
""",
            encoding="utf-8",
        )
        body = f"""---
change_version: 1
previous_change: {self.expected_head}
actor: human:fixture
writer_role: human
recorded_at: 2026-08-10T16:01:00Z
purpose: "Prove stale lifecycle targets fail"
adds:
  - path: counterparties/vendors/example-vendor-r3.md
    sha256: {_sha256(vendor_r3)}
    ref: opff:fixture:vendor:example@01JRL000000000000000000010
  - path: lifecycle_events/stale-remove-vendor.md
    sha256: {_sha256(stale_event)}
    ref: opff:fixture:lifecycle:stale-remove-vendor@01JRL000000000000000000011
checks:
  revision_lifecycle_fixture: passed
---

# Stale lifecycle change
"""
        new_head = _write_receipt(self.pack, body)
        report = validate_revision_pack(self.pack, expected_head=new_head)
        rules = {problem.rule for problem in report.errors}
        self.assertIn("lifecycle_stale", rules)

    def test_revision_fork_fails(self) -> None:
        fork = self.pack / "counterparties" / "vendors" / "example-vendor-fork.md"
        fork.write_text(
            """---
okf_version: "0.2"
opff_version: "NEXT"
profile: opff
kind: vendor
opff_id: opff:fixture:vendor:example
revision: 01JRL000000000000000000020
record_class: source
recorded_at: 2026-08-10T16:10:00Z
recorded_by: job:dally
title: "Example Vendor fork"
supersedes: opff:fixture:vendor:example@01JRL000000000000000000002
---

# Forked vendor tip

This supersedes r1 while r2 already supersedes r1, creating two tips.
""",
            encoding="utf-8",
        )
        body = f"""---
change_version: 1
previous_change: {self.expected_head}
actor: job:dally
writer_role: import
recorded_at: 2026-08-10T16:10:00Z
purpose: "Prove revision forks fail"
adds:
  - path: counterparties/vendors/example-vendor-fork.md
    sha256: {_sha256(fork)}
    ref: opff:fixture:vendor:example@01JRL000000000000000000020
checks:
  revision_lifecycle_fixture: passed
---

# Fork change
"""
        new_head = _write_receipt(self.pack, body)
        report = validate_revision_pack(self.pack, expected_head=new_head)
        rules = {problem.rule for problem in report.errors}
        self.assertIn("revision_fork", rules)

    def test_missing_predecessor_fails(self) -> None:
        orphan = self.pack / "counterparties" / "vendors" / "orphan-vendor.md"
        orphan.write_text(
            """---
okf_version: "0.2"
opff_version: "NEXT"
profile: opff
kind: vendor
opff_id: opff:fixture:vendor:orphan
revision: 01JRL000000000000000000030
record_class: source
recorded_at: 2026-08-10T16:20:00Z
recorded_by: job:dally
title: "Orphan vendor"
supersedes: opff:fixture:vendor:orphan@01JRL000000000000000000029
---

# Orphan
""",
            encoding="utf-8",
        )
        body = f"""---
change_version: 1
previous_change: {self.expected_head}
actor: job:dally
writer_role: import
recorded_at: 2026-08-10T16:20:00Z
purpose: "Prove missing predecessor fails"
adds:
  - path: counterparties/vendors/orphan-vendor.md
    sha256: {_sha256(orphan)}
    ref: opff:fixture:vendor:orphan@01JRL000000000000000000030
checks:
  revision_lifecycle_fixture: passed
---

# Missing predecessor change
"""
        new_head = _write_receipt(self.pack, body)
        self.assertIn("supersedes_missing", {
            problem.rule
            for problem in validate_revision_pack(
                self.pack, expected_head=new_head
            ).errors
        })

    def test_cross_object_supersedes_fails(self) -> None:
        bad = self.pack / "counterparties" / "vendors" / "cross-object.md"
        bad.write_text(
            """---
okf_version: "0.2"
opff_version: "NEXT"
profile: opff
kind: vendor
opff_id: opff:fixture:vendor:cross
revision: 01JRL000000000000000000040
record_class: source
recorded_at: 2026-08-10T16:30:00Z
recorded_by: job:dally
title: "Cross object"
supersedes: opff:fixture:vendor:example@01JRL000000000000000000003
---

# Cross-object supersedes
""",
            encoding="utf-8",
        )
        body = f"""---
change_version: 1
previous_change: {self.expected_head}
actor: job:dally
writer_role: import
recorded_at: 2026-08-10T16:30:00Z
purpose: "Prove cross-object supersedes fails"
adds:
  - path: counterparties/vendors/cross-object.md
    sha256: {_sha256(bad)}
    ref: opff:fixture:vendor:cross@01JRL000000000000000000040
checks:
  revision_lifecycle_fixture: passed
---

# Cross-object change
"""
        new_head = _write_receipt(self.pack, body)
        self.assertIn("supersedes_cross_object", {
            problem.rule
            for problem in validate_revision_pack(
                self.pack, expected_head=new_head
            ).errors
        })

    def test_incompatible_record_class_revision_fails(self) -> None:
        bad = self.pack / "counterparties" / "vendors" / "class-flip.md"
        bad.write_text(
            """---
okf_version: "0.2"
opff_version: "NEXT"
profile: opff
kind: vendor
opff_id: opff:fixture:vendor:example
revision: 01JRL000000000000000000050
record_class: judgment
recorded_at: 2026-08-10T16:40:00Z
recorded_by: job:tally
title: "Class flip"
supersedes: opff:fixture:vendor:example@01JRL000000000000000000003
---

# Incompatible record_class
""",
            encoding="utf-8",
        )
        body = f"""---
change_version: 1
previous_change: {self.expected_head}
actor: job:tally
writer_role: judgment
recorded_at: 2026-08-10T16:40:00Z
purpose: "Prove record_class flip fails"
adds:
  - path: counterparties/vendors/class-flip.md
    sha256: {_sha256(bad)}
    ref: opff:fixture:vendor:example@01JRL000000000000000000050
checks:
  revision_lifecycle_fixture: passed
---

# Record class flip change
"""
        new_head = _write_receipt(self.pack, body)
        self.assertIn("revision_record_class", {
            problem.rule
            for problem in validate_revision_pack(
                self.pack, expected_head=new_head
            ).errors
        })

    def test_restore_from_active_fails(self) -> None:
        event = self.pack / "lifecycle_events" / "bad-restore-vendor.md"
        event.write_text(
            """---
okf_version: "0.2"
opff_version: "NEXT"
profile: opff
kind: lifecycle_event
opff_id: opff:fixture:lifecycle:bad-restore-vendor
revision: 01JRL000000000000000000060
record_class: operation
recorded_at: 2026-08-10T16:50:00Z
recorded_by: human:fixture
subject: opff:fixture:vendor:example
expected_revision: opff:fixture:vendor:example@01JRL000000000000000000003
action: restored
reason: "Invalid restore from active."
---

# Bad restore
""",
            encoding="utf-8",
        )
        body = f"""---
change_version: 1
previous_change: {self.expected_head}
actor: human:fixture
writer_role: human
recorded_at: 2026-08-10T16:50:00Z
purpose: "Prove invalid restore fails"
adds:
  - path: lifecycle_events/bad-restore-vendor.md
    sha256: {_sha256(event)}
    ref: opff:fixture:lifecycle:bad-restore-vendor@01JRL000000000000000000060
checks:
  revision_lifecycle_fixture: passed
---

# Bad restore change
"""
        new_head = _write_receipt(self.pack, body)
        self.assertIn("lifecycle_transition", {
            problem.rule
            for problem in validate_revision_pack(
                self.pack, expected_head=new_head
            ).errors
        })

    def test_merged_requires_surviving(self) -> None:
        event = self.pack / "lifecycle_events" / "merge-without-surviving.md"
        event.write_text(
            """---
okf_version: "0.2"
opff_version: "NEXT"
profile: opff
kind: lifecycle_event
opff_id: opff:fixture:lifecycle:merge-vendor
revision: 01JRL000000000000000000070
record_class: operation
recorded_at: 2026-08-10T17:00:00Z
recorded_by: human:fixture
subject: opff:fixture:vendor:example
expected_revision: opff:fixture:vendor:example@01JRL000000000000000000003
action: merged
reason: "Missing surviving field."
---

# Merge without surviving
""",
            encoding="utf-8",
        )
        body = f"""---
change_version: 1
previous_change: {self.expected_head}
actor: human:fixture
writer_role: human
recorded_at: 2026-08-10T17:00:00Z
purpose: "Prove merged requires surviving"
adds:
  - path: lifecycle_events/merge-without-surviving.md
    sha256: {_sha256(event)}
    ref: opff:fixture:lifecycle:merge-vendor@01JRL000000000000000000070
checks:
  revision_lifecycle_fixture: passed
---

# Merge without surviving
"""
        new_head = _write_receipt(self.pack, body)
        self.assertIn("lifecycle_surviving", {
            problem.rule
            for problem in validate_revision_pack(
                self.pack, expected_head=new_head
            ).errors
        })

    def test_invalid_chain_yields_no_projection(self) -> None:
        """Tampered committed bytes must not produce records/objects/projection."""
        target = self.pack / "identity" / "people" / "example-person.md"
        target.write_text(target.read_text(encoding="utf-8") + "tampered\n", encoding="utf-8")
        report = validate_revision_pack(self.pack, expected_head=self.expected_head)
        rules = {problem.rule for problem in report.errors}
        self.assertTrue(
            any(rule.startswith("chain_") for rule in rules),
            f"expected chain_* error, got {rules}",
        )
        self.assertIn("chain_file_hash", rules)
        self.assertEqual(report.records, [])
        self.assertEqual(report.objects, {})
        self.assertEqual(report.active_projection, {})

    def test_symlink_committed_file_yields_no_projection(self) -> None:
        """Symlinked inventory path is a chain error; never read into projection."""
        person = self.pack / "identity" / "people" / "example-person.md"
        backup = person.read_bytes()
        person.unlink()
        decoy = self.pack / "identity" / "people" / "decoy-outside.md"
        decoy.write_bytes(backup)
        person.symlink_to(decoy.name)
        report = validate_revision_pack(self.pack, expected_head=self.expected_head)
        rules = {problem.rule for problem in report.errors}
        self.assertTrue(
            any(rule.startswith("chain_") for rule in rules),
            f"expected chain_* error, got {rules}",
        )
        self.assertEqual(report.records, [])
        self.assertEqual(report.objects, {})
        self.assertEqual(report.active_projection, {})

    def test_supersedes_parent_committed_after_child_fails(self) -> None:
        """supersedes requires an already-committed prior revision."""
        child = self.pack / "counterparties" / "vendors" / "late-parent-child.md"
        parent = self.pack / "counterparties" / "vendors" / "late-parent-root.md"
        child.write_text(
            """---
okf_version: "0.2"
opff_version: "NEXT"
profile: opff
kind: vendor
opff_id: opff:fixture:vendor:late-parent
revision: 01JRL000000000000000000081
record_class: source
recorded_at: 2026-08-10T17:10:00Z
recorded_by: job:dally
title: "Child before parent"
supersedes: opff:fixture:vendor:late-parent@01JRL000000000000000000080
---

# Child committed before parent
""",
            encoding="utf-8",
        )
        parent.write_text(
            """---
okf_version: "0.2"
opff_version: "NEXT"
profile: opff
kind: vendor
opff_id: opff:fixture:vendor:late-parent
revision: 01JRL000000000000000000080
record_class: source
recorded_at: 2026-08-10T17:11:00Z
recorded_by: job:dally
title: "Parent after child"
---

# Parent committed after child
""",
            encoding="utf-8",
        )
        body = f"""---
change_version: 1
previous_change: {self.expected_head}
actor: job:dally
writer_role: import
recorded_at: 2026-08-10T17:11:00Z
purpose: "Prove parent-after-child supersedes is rejected"
adds:
  - path: counterparties/vendors/late-parent-child.md
    sha256: {_sha256(child)}
    ref: opff:fixture:vendor:late-parent@01JRL000000000000000000081
  - path: counterparties/vendors/late-parent-root.md
    sha256: {_sha256(parent)}
    ref: opff:fixture:vendor:late-parent@01JRL000000000000000000080
checks:
  revision_lifecycle_fixture: passed
---

# Parent-after-child supersedes
"""
        new_head = _write_receipt(self.pack, body)
        report = validate_revision_pack(self.pack, expected_head=new_head)
        rules = {problem.rule for problem in report.errors}
        self.assertIn("supersedes_order", rules)
        self.assertEqual(report.active_projection, {})

    def test_graph_error_empties_active_projection(self) -> None:
        """Envelope/graph/lifecycle errors must not look like an active view."""
        fork = self.pack / "counterparties" / "vendors" / "example-vendor-fork2.md"
        fork.write_text(
            """---
okf_version: "0.2"
opff_version: "NEXT"
profile: opff
kind: vendor
opff_id: opff:fixture:vendor:example
revision: 01JRL000000000000000000090
record_class: source
recorded_at: 2026-08-10T17:20:00Z
recorded_by: job:dally
title: "Fork for projection gate"
supersedes: opff:fixture:vendor:example@01JRL000000000000000000002
---

# Fork
""",
            encoding="utf-8",
        )
        body = f"""---
change_version: 1
previous_change: {self.expected_head}
actor: job:dally
writer_role: import
recorded_at: 2026-08-10T17:20:00Z
purpose: "Prove active_projection fails closed on graph error"
adds:
  - path: counterparties/vendors/example-vendor-fork2.md
    sha256: {_sha256(fork)}
    ref: opff:fixture:vendor:example@01JRL000000000000000000090
checks:
  revision_lifecycle_fixture: passed
---

# Fork for projection gate
"""
        new_head = _write_receipt(self.pack, body)
        report = validate_revision_pack(self.pack, expected_head=new_head)
        self.assertIn("revision_fork", {p.rule for p in report.errors})
        self.assertEqual(report.active_projection, {})
        # Diagnostics may remain; projection must not.
        self.assertTrue(report.records)

    def test_detached_anchor_semantics_unchanged(self) -> None:
        report = validate_revision_pack(self.pack)
        rules = {problem.rule for problem in report.errors}
        self.assertIn("chain_history_recency_unknown", rules)
        self.assertEqual(report.records, [])
        self.assertEqual(report.objects, {})
        self.assertEqual(report.active_projection, {})


if __name__ == "__main__":
    unittest.main()
