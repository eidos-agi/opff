"""Validate vNext record envelopes, revision graphs, and lifecycle events.

This is a bounded stdlib proof for DESIGN-opff-vnext.md. It is not a SPEC claim,
not a Tally writer, and not executable-pack machinery.

Canonical files must not be deleted or rewritten. Lifecycle is additive and is
folded only in committed change-chain order.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path, PurePosixPath
from typing import Any

try:
    from _hashlib import openssl_sha256 as sha256
except ImportError:  # pragma: no cover - non-CPython fallback
    from hashlib import sha256

from .change_chain import ChangeChainReport, validate_change_chain
from .validate import as_list, check_secrets, markdown_body, parse_frontmatter


# Logical ids reuse the portable OPFF id shape.
OPFF_ID_RE = re.compile(
    r"^opff:[a-z0-9][a-z0-9._-]*(?::[a-z0-9][a-z0-9._-]*){1,8}$"
)
REVISION_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
PINNED_REF_RE = re.compile(
    r"^(?P<opff_id>opff:[a-z0-9][a-z0-9._-]*(?::[a-z0-9][a-z0-9._-]*){1,8})"
    r"@(?P<revision>[A-Za-z0-9._-]{1,128})$"
)

RECORD_CLASSES = frozenset({"source", "judgment", "management", "operation"})
LIFECYCLE_ACTIONS = frozenset({"removed", "voided", "merged", "restored"})
LIFECYCLE_KIND = "lifecycle_event"
CORE_CONTRACT = "opff-vnext-core-1"
ACTOR_RE = re.compile(r"^(human|job|agent):[A-Za-z0-9][A-Za-z0-9._-]*$")
DECIMAL_RE = re.compile(r"^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$")
COUNTRY_RE = re.compile(r"^[A-Z]{2}$")
CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
LOCATOR_RE = re.compile(r"^(credential|knox|state):[A-Za-z0-9][A-Za-z0-9:._/-]*$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
MAX_EMBEDDED_SOURCE_BYTES = 8 * 1024 * 1024

CORE_KIND_RULES: dict[str, tuple[str, str]] = {
    "household": ("source", "index.md"),
    "person": ("source", "identity/people/"),
    "address": ("source", "identity/addresses/"),
    "legal_entity": ("source", "identity/legal_entities/"),
    "ownership_interest": ("source", "identity/ownership_interests/"),
    "source_connection": ("source", "provenance/source_connections/"),
    "collection_receipt": ("operation", "provenance/collection_receipts/"),
    "external_record": ("source", "provenance/external_records/"),
    "account": ("source", "resources/accounts/"),
    "transaction_observation": ("source", "cash_flow/transactions/"),
    "vendor": ("source", "counterparties/vendors/"),
    "vendor_account": ("source", "counterparties/vendor_accounts/"),
    "product": ("source", "counterparties/products/"),
    "transaction_judgment": ("judgment", "judgment/transaction_judgments/"),
    "journal_entry": ("judgment", "judgment/journal_entries/"),
    "agreement": ("source", "obligations/agreements/"),
    "obligation": ("source", "obligations/obligations/"),
    "invoice": ("source", "obligations/invoices/"),
    "entitlement": ("source", "obligations/entitlements/"),
    "decision": ("management", "management/decisions/"),
    "todo": ("management", "management/todos/"),
    "interview": ("management", "management/interviews/"),
    "interview_turn": ("management", "management/interview_turns/"),
    "interview_response": ("management", "management/interview_responses/"),
    "lifecycle_event": ("operation", "lifecycle_events/"),
}


@dataclass(frozen=True)
class RevisionProblem:
    level: str
    rule: str
    detail: str


@dataclass
class CommittedRecord:
    path: str
    receipt_id: str
    kind: str
    opff_id: str
    revision: str
    record_class: str
    recorded_at: str
    recorded_by: str
    supersedes: str | None
    change_actor: str
    writer_role: str
    committed_by: str
    frontmatter: dict[str, Any]
    body: str = ""


@dataclass
class LogicalObjectState:
    opff_id: str
    record_class: str
    kind: str
    root_revision: str
    tip_revision: str
    lifecycle: str = "active"  # active | removed | voided | merged
    surviving: str | None = None
    paths: list[str] = field(default_factory=list)

    @property
    def tip_ref(self) -> str:
        return f"{self.opff_id}@{self.tip_revision}"

    @property
    def is_active(self) -> bool:
        return self.lifecycle == "active"


@dataclass
class RevisionReport:
    pack: Path
    chain: ChangeChainReport | None = None
    problems: list[RevisionProblem] = field(default_factory=list)
    records: list[CommittedRecord] = field(default_factory=list)
    # Logical objects after revision-graph + lifecycle fold (includes inactive).
    objects: dict[str, LogicalObjectState] = field(default_factory=dict)

    @property
    def errors(self) -> list[RevisionProblem]:
        return [problem for problem in self.problems if problem.level == "error"]

    @property
    def active_projection(self) -> dict[str, LogicalObjectState]:
        """Active logical objects only when the pack has zero validation errors.

        Any chain, envelope, graph, or lifecycle error yields an empty projection
        so a partial view cannot look authoritative.
        """
        if self.errors:
            return {}
        return {
            opff_id: state
            for opff_id, state in self.objects.items()
            if state.is_active
        }


def parse_pinned_ref(value: str) -> tuple[str, str] | None:
    match = PINNED_REF_RE.fullmatch(value)
    if not match:
        return None
    return match.group("opff_id"), match.group("revision")


def _err(rule: str, detail: str) -> RevisionProblem:
    return RevisionProblem("error", rule, detail)


def _chain_errors_block_fold(chain: ChangeChainReport) -> list[RevisionProblem]:
    """Return chain errors that make revision/lifecycle validation unsafe.

    Detached-anchor recency is enforced by change_chain when expected_head is
    omitted or mismatched. This module does not invent alternate authority.
    """
    blocking: list[RevisionProblem] = []
    for problem in chain.errors:
        blocking.append(
            RevisionProblem(problem.level, f"chain_{problem.rule}", problem.detail)
        )
    return blocking


def _require_string(fm: dict[str, Any], key: str) -> str | None:
    value = fm.get(key)
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _parse_envelope(
    path: str,
    receipt_id: str,
    receipt_metadata: dict[str, str],
    text: str,
) -> tuple[CommittedRecord | None, list[RevisionProblem]]:
    problems: list[RevisionProblem] = []
    for problem in check_secrets(text):
        problems.append(_err(problem.rule, f"{path}: {problem.detail}"))
    try:
        fm = parse_frontmatter(text)
    except Exception as exc:  # fail closed on parser failure
        return None, [_err("envelope_parse", f"{path}: {exc}")]

    kind = _require_string(fm, "kind")
    opff_id = _require_string(fm, "opff_id")
    revision = _require_string(fm, "revision")
    record_class = _require_string(fm, "record_class")
    recorded_at = _require_string(fm, "recorded_at")
    recorded_by = _require_string(fm, "recorded_by")

    if kind is None:
        problems.append(_err("envelope_kind", f"{path}: kind is required"))
    if opff_id is None or not OPFF_ID_RE.fullmatch(opff_id or ""):
        problems.append(_err("envelope_opff_id", f"{path}: opff_id is required and must match opff:…"))
        opff_id = opff_id or ""
    if revision is None or not REVISION_RE.fullmatch(revision or ""):
        problems.append(
            _err("envelope_revision", f"{path}: revision is required and must be a pinned token")
        )
        revision = revision or ""
    if record_class is None or record_class not in RECORD_CLASSES:
        problems.append(
            _err(
                "envelope_record_class",
                f"{path}: record_class must be one of {sorted(RECORD_CLASSES)}",
            )
        )
        record_class = record_class or ""
    if recorded_at is None:
        problems.append(_err("envelope_recorded_at", f"{path}: recorded_at is required"))
        recorded_at = ""
    if recorded_by is None:
        problems.append(_err("envelope_recorded_by", f"{path}: recorded_by is required"))
        recorded_by = ""

    supersedes_raw = fm.get("supersedes")
    supersedes: str | None = None
    if supersedes_raw is not None:
        if not isinstance(supersedes_raw, str) or not supersedes_raw.strip():
            problems.append(
                _err("envelope_supersedes", f"{path}: supersedes must be a pinned opff_id@revision")
            )
        else:
            supersedes = supersedes_raw.strip()
            if parse_pinned_ref(supersedes) is None:
                problems.append(
                    _err(
                        "envelope_supersedes",
                        f"{path}: supersedes must be pinned form opff_id@revision, not a bare id",
                    )
                )

    if problems:
        return None, problems

    assert kind is not None
    return (
        CommittedRecord(
            path=path,
            receipt_id=receipt_id,
            kind=kind,
            opff_id=opff_id,
            revision=revision,
            record_class=record_class,
            recorded_at=recorded_at,
            recorded_by=recorded_by,
            supersedes=supersedes,
            change_actor=receipt_metadata.get("actor", ""),
            writer_role=receipt_metadata.get("writer_role", ""),
            committed_by=receipt_metadata.get("committed_by", ""),
            frontmatter=fm,
            body=markdown_body(text),
        ),
        [],
    )


def _record_error(record: CommittedRecord, rule: str, detail: str) -> RevisionProblem:
    return _err(rule, f"{record.path}: {detail}")


def _parse_date(value: Any) -> date | None:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _parse_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or "T" not in value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def _parse_temporal(value: Any) -> date | datetime | None:
    return _parse_date(value) or _parse_datetime(value)


def _decimal(value: Any) -> Decimal | None:
    if not isinstance(value, str) or not DECIMAL_RE.fullmatch(value):
        return None
    try:
        return Decimal(value)
    except InvalidOperation:
        return None


def _check_money(
    record: CommittedRecord, value: Any, field_name: str
) -> list[RevisionProblem]:
    if not isinstance(value, dict):
        return [_record_error(record, field_name, f"{field_name} must be exact money")]
    problems: list[RevisionProblem] = []
    if _decimal(value.get("value")) is None:
        problems.append(
            _record_error(
                record,
                f"{field_name}.value",
                f"{field_name}.value must be a quoted exact decimal string",
            )
        )
    if not CURRENCY_RE.fullmatch(str(value.get("currency") or "")):
        problems.append(
            _record_error(
                record,
                f"{field_name}.currency",
                f"{field_name}.currency must be a three-letter uppercase code",
            )
        )
    return problems


def _check_external_snapshot(record: CommittedRecord) -> list[RevisionProblem]:
    problems: list[RevisionProblem] = []
    body_bytes = record.body.encode("utf-8")
    declared = str(record.frontmatter.get("snapshot_sha256") or "")
    if not record.body.strip():
        problems.append(_record_error(record, "snapshot", "external_record needs a snapshot body"))
    if not SHA256_RE.fullmatch(declared):
        problems.append(
            _record_error(record, "snapshot_sha256", "snapshot_sha256 must be lowercase SHA-256")
        )
    elif sha256(body_bytes).hexdigest() != declared:
        problems.append(
            _record_error(record, "snapshot_sha256", "snapshot body does not match snapshot_sha256")
        )

    encoding = record.frontmatter.get("content_encoding")
    if encoding is None:
        return problems
    if encoding != "base64":
        problems.append(_record_error(record, "content_encoding", "content_encoding must be base64"))
        return problems
    if len(body_bytes) > (MAX_EMBEDDED_SOURCE_BYTES * 2):
        problems.append(_record_error(record, "snapshot_size", "encoded snapshot exceeds size limit"))
        return problems
    try:
        decoded = base64.b64decode("".join(record.body.split()), validate=True)
    except (ValueError, binascii.Error):
        problems.append(_record_error(record, "snapshot_base64", "snapshot body is not valid base64"))
        return problems
    if len(decoded) > MAX_EMBEDDED_SOURCE_BYTES:
        problems.append(_record_error(record, "snapshot_size", "decoded snapshot exceeds size limit"))
        return problems
    source_sha256 = str(record.frontmatter.get("source_sha256") or "")
    if not SHA256_RE.fullmatch(source_sha256):
        problems.append(_record_error(record, "source_sha256", "source_sha256 must be lowercase SHA-256"))
    elif sha256(decoded).hexdigest() != source_sha256:
        problems.append(_record_error(record, "source_sha256", "decoded source does not match source_sha256"))
    try:
        decoded_text = decoded.decode("utf-8", errors="strict")
    except UnicodeError:
        problems.append(_record_error(record, "snapshot_utf8", "embedded OPFF source must be UTF-8"))
    else:
        for secret in check_secrets(decoded_text):
            problems.append(_record_error(record, secret.rule, secret.detail))
    source_path = record.frontmatter.get("source_path")
    if not isinstance(source_path, str):
        problems.append(_record_error(record, "source_path", "base64 snapshots require source_path"))
    else:
        path = PurePosixPath(source_path)
        if path.is_absolute() or path.as_posix() != source_path or ".." in path.parts:
            problems.append(_record_error(record, "source_path", "source_path must be a safe relative path"))
    return problems


def _require_string_list(
    record: CommittedRecord,
    field_name: str,
    *,
    required: bool = True,
) -> tuple[list[str], list[RevisionProblem]]:
    value = record.frontmatter.get(field_name)
    if value is None and not required:
        return [], []
    if not isinstance(value, list) or (required and not value) or not all(
        isinstance(item, str) and item.strip() for item in value
    ):
        return [], [
            _record_error(
                record,
                field_name,
                f"{field_name} must be {'a non-empty' if required else 'a'} list of strings",
            )
        ]
    return [item.strip() for item in value], []


def _check_reference(
    record: CommittedRecord,
    field_name: str,
    by_id: dict[str, CommittedRecord],
    by_ref: dict[str, CommittedRecord],
    *,
    expected_kinds: set[str] | None = None,
    pinned: bool = False,
    many: bool = False,
    required: bool = True,
) -> list[RevisionProblem]:
    raw = record.frontmatter.get(field_name)
    if raw is None:
        return (
            [_record_error(record, field_name, f"{field_name} is required")]
            if required
            else []
        )
    values = raw if many and isinstance(raw, list) else [raw]
    if many and (not isinstance(raw, list) or (required and not raw)):
        return [
            _record_error(record, field_name, f"{field_name} must be a non-empty list")
        ]
    problems: list[RevisionProblem] = []
    for value in values:
        if not isinstance(value, str) or not value:
            problems.append(
                _record_error(record, field_name, f"{field_name} references must be strings")
            )
            continue
        target: CommittedRecord | None
        if pinned:
            if parse_pinned_ref(value) is None:
                problems.append(
                    _record_error(
                        record,
                        f"{field_name}_pin",
                        f"{field_name} must pin opff_id@revision",
                    )
                )
                continue
            target = by_ref.get(value)
        else:
            if not OPFF_ID_RE.fullmatch(value):
                problems.append(
                    _record_error(
                        record,
                        f"{field_name}_shape",
                        f"{field_name} must be a bare logical opff_id",
                    )
                )
                continue
            target = by_id.get(value)
        if target is None:
            problems.append(
                _record_error(record, f"{field_name}_ref", f"{field_name} target {value!r} is missing")
            )
        elif expected_kinds is not None and target.kind not in expected_kinds:
            problems.append(
                _record_error(
                    record,
                    f"{field_name}_kind",
                    f"{field_name} target is {target.kind!r}, expected {sorted(expected_kinds)}",
                )
            )
    return problems


def _validate_core_contract(records: list[CommittedRecord]) -> list[RevisionProblem]:
    problems: list[RevisionProblem] = []
    household_records = [record for record in records if record.kind == "household"]
    declaring = [
        record
        for record in household_records
        if CORE_CONTRACT in as_list(record.frontmatter.get("contracts"))
    ]
    if not declaring:
        return problems

    household_ids = {record.opff_id for record in household_records}
    if len(household_ids) != 1:
        problems.append(
            _err("core_household", f"{CORE_CONTRACT} requires exactly one household object")
        )
        return problems
    face = household_records[-1]
    if CORE_CONTRACT not in as_list(face.frontmatter.get("contracts")):
        problems.append(
            _record_error(face, "core_contract_downgrade", "latest household revision removed the core contract")
        )

    canonical_writer = str(face.frontmatter.get("canonical_writer") or "")
    if not ACTOR_RE.fullmatch(canonical_writer):
        problems.append(
            _record_error(face, "canonical_writer", "canonical_writer must be an actor id")
        )

    by_id: dict[str, CommittedRecord] = {}
    by_ref: dict[str, CommittedRecord] = {}
    for record in records:
        by_id.setdefault(record.opff_id, record)
        by_ref[f"{record.opff_id}@{record.revision}"] = record

    for record in records:
        rule = CORE_KIND_RULES.get(record.kind)
        if rule is None:
            problems.append(
                _record_error(
                    record,
                    "core_kind",
                    f"kind {record.kind!r} is not covered by {CORE_CONTRACT}",
                )
            )
            continue
        expected_class, expected_path = rule
        if record.record_class != expected_class:
            problems.append(
                _record_error(
                    record,
                    "core_record_class",
                    f"{record.kind} requires record_class {expected_class!r}",
                )
            )
        if expected_path == "index.md":
            path_ok = record.path == expected_path
        else:
            path_ok = record.path.startswith(expected_path) and record.path.endswith(".md")
        if not path_ok:
            problems.append(
                _record_error(
                    record,
                    "core_path",
                    f"{record.kind} must live at or under {expected_path}",
                )
            )

        fm = record.frontmatter
        if fm.get("okf_version") != "0.2":
            problems.append(_record_error(record, "core_okf_version", "okf_version must be 0.2"))
        if fm.get("opff_version") != "NEXT":
            problems.append(_record_error(record, "core_opff_version", "opff_version must be NEXT"))
        if fm.get("profile") != "opff":
            problems.append(_record_error(record, "core_profile", "profile must be opff"))
        if not isinstance(fm.get("title"), str) or not str(fm.get("title") or "").strip():
            problems.append(_record_error(record, "title", "title is required"))
        if _parse_datetime(record.recorded_at) is None:
            problems.append(
                _record_error(record, "recorded_at", "recorded_at must be a timezone-aware ISO timestamp")
            )
        if not ACTOR_RE.fullmatch(record.recorded_by):
            problems.append(_record_error(record, "recorded_by", "recorded_by must be an actor id"))
        if record.change_actor != record.recorded_by:
            problems.append(
                _record_error(
                    record,
                    "receipt_actor",
                    "receipt actor must equal the added record's recorded_by",
                )
            )
        if record.committed_by != canonical_writer:
            problems.append(
                _record_error(
                    record,
                    "canonical_committer",
                    "receipt committed_by must equal the household canonical_writer",
                )
            )
        allowed_classes = {
            "human": RECORD_CLASSES,
            "import": frozenset({"source", "operation"}),
            "judgment": frozenset({"judgment", "management"}),
        }.get(record.writer_role)
        if allowed_classes is None:
            problems.append(
                _record_error(record, "writer_role", f"unsupported writer_role {record.writer_role!r}")
            )
        elif record.record_class not in allowed_classes:
            problems.append(
                _record_error(
                    record,
                    "writer_acl",
                    f"writer_role {record.writer_role!r} cannot add {record.record_class!r} records",
                )
            )
        if record.writer_role == "import" and record.record_class == "operation" and record.kind not in {
            "collection_receipt",
            "lifecycle_event",
        }:
            problems.append(
                _record_error(record, "writer_acl", "import operation is not an allowed bounded kind")
            )

    problems.extend(_validate_core_kinds(records, by_id, by_ref))
    return problems


def _required_string(record: CommittedRecord, field_name: str) -> list[RevisionProblem]:
    value = record.frontmatter.get(field_name)
    if isinstance(value, str) and value.strip():
        return []
    return [_record_error(record, field_name, f"{field_name} is required")]


def _enum_field(
    record: CommittedRecord, field_name: str, allowed: set[str]
) -> list[RevisionProblem]:
    value = str(record.frontmatter.get(field_name) or "")
    if value in allowed:
        return []
    return [
        _record_error(
            record, field_name, f"{field_name}={value!r} must be one of {sorted(allowed)}"
        )
    ]


def _iso_field(
    record: CommittedRecord,
    field_name: str,
    *,
    timestamp: bool = False,
    optional: bool = False,
) -> list[RevisionProblem]:
    value = record.frontmatter.get(field_name)
    if value is None and optional:
        return []
    parser = _parse_datetime if timestamp else _parse_temporal
    if parser(value) is not None:
        return []
    expected = "timezone-aware ISO timestamp" if timestamp else "ISO date or timestamp"
    return [_record_error(record, field_name, f"{field_name} must be an {expected}")]


def _validate_core_kinds(
    records: list[CommittedRecord],
    by_id: dict[str, CommittedRecord],
    by_ref: dict[str, CommittedRecord],
) -> list[RevisionProblem]:
    problems: list[RevisionProblem] = []

    for record in records:
        fm = record.frontmatter
        kind = record.kind

        if kind == "household":
            problems.extend(
                _enum_field(
                    record,
                    "status",
                    {"bootstrap", "importing", "reconciling", "operating", "archived"},
                )
            )
            problems.extend(
                _check_reference(
                    record,
                    "members",
                    by_id,
                    by_ref,
                    expected_kinds={"person"},
                    many=True,
                )
            )

        elif kind == "person":
            name = fm.get("name")
            if not isinstance(name, dict) or not str(name.get("display") or "").strip():
                problems.append(_record_error(record, "name", "name.display is required"))
            problems.extend(_enum_field(record, "status", {"active", "inactive", "deceased"}))
            if fm.get("addresses") is not None:
                problems.extend(
                    _check_reference(
                        record,
                        "addresses",
                        by_id,
                        by_ref,
                        expected_kinds={"address"},
                        many=True,
                        required=False,
                    )
                )

        elif kind == "address":
            problems.extend(
                _enum_field(
                    record,
                    "address_kind",
                    {"residence", "mailing", "registered", "headquarters", "service", "other"},
                )
            )
            problems.extend(
                _check_reference(
                    record,
                    "subjects",
                    by_id,
                    by_ref,
                    expected_kinds={"person", "household", "legal_entity"},
                    many=True,
                )
            )
            _lines, line_problems = _require_string_list(record, "lines")
            problems.extend(line_problems)
            for field_name in ("locality", "region", "postal_code"):
                problems.extend(_required_string(record, field_name))
            if not COUNTRY_RE.fullmatch(str(fm.get("country") or "")):
                problems.append(
                    _record_error(record, "country", "country must be ISO 3166-1 alpha-2")
                )
            if _parse_date(fm.get("valid_from")) is None:
                problems.append(_record_error(record, "valid_from", "valid_from must be an ISO date"))
            valid_to = fm.get("valid_to")
            if valid_to is not None and _parse_date(valid_to) is None:
                problems.append(_record_error(record, "valid_to", "valid_to must be an ISO date"))
            start = _parse_date(fm.get("valid_from"))
            end = _parse_date(valid_to)
            if start and end and end < start:
                problems.append(_record_error(record, "valid_to", "valid_to precedes valid_from"))
            problems.extend(_enum_field(record, "sensitivity", {"personal", "restricted"}))

        elif kind == "legal_entity":
            problems.extend(_required_string(record, "registered_name"))
            problems.extend(
                _enum_field(
                    record,
                    "legal_form",
                    {
                        "llc",
                        "corporation",
                        "partnership",
                        "trust",
                        "nonprofit",
                        "sole_proprietorship",
                        "other",
                    },
                )
            )
            problems.extend(
                _enum_field(record, "status", {"proposed", "active", "inactive", "dissolved"})
            )
            jurisdiction = fm.get("jurisdiction")
            if jurisdiction is not None:
                if not isinstance(jurisdiction, dict):
                    problems.append(
                        _record_error(record, "jurisdiction", "jurisdiction must be a map")
                    )
                elif jurisdiction.get("country") and not COUNTRY_RE.fullmatch(
                    str(jurisdiction.get("country"))
                ):
                    problems.append(
                        _record_error(
                            record, "jurisdiction.country", "jurisdiction.country must be alpha-2"
                        )
                    )
            registration = fm.get("registration")
            if registration is not None and (
                not isinstance(registration, dict)
                or not str(registration.get("authority") or "").strip()
                or not str(registration.get("identifier") or "").strip()
            ):
                problems.append(
                    _record_error(
                        record,
                        "registration",
                        "registration needs non-empty authority and identifier",
                    )
                )
            if fm.get("formed_at") is not None and _parse_date(fm.get("formed_at")) is None:
                problems.append(_record_error(record, "formed_at", "formed_at must be an ISO date"))
            for field_name in ("registered_address", "headquarters_address"):
                if fm.get(field_name) is not None:
                    problems.extend(
                        _check_reference(
                            record,
                            field_name,
                            by_id,
                            by_ref,
                            expected_kinds={"address"},
                            required=False,
                        )
                    )

        elif kind == "ownership_interest":
            problems.extend(
                _check_reference(
                    record,
                    "owner",
                    by_id,
                    by_ref,
                    expected_kinds={"person", "household", "legal_entity"},
                )
            )
            problems.extend(_check_reference(record, "owned", by_id, by_ref))
            problems.extend(
                _enum_field(
                    record,
                    "interest_kind",
                    {"direct", "indirect", "beneficial", "economic", "legal"},
                )
            )
            percentage = fm.get("percentage")
            if percentage is not None:
                number = _decimal(percentage)
                if number is None or number < 0 or number > 100:
                    problems.append(
                        _record_error(
                            record,
                            "percentage",
                            "percentage must be a quoted exact decimal from 0 through 100",
                        )
                    )
            if _parse_date(fm.get("effective_from")) is None:
                problems.append(
                    _record_error(record, "effective_from", "effective_from must be an ISO date")
                )
            effective_to = fm.get("effective_to")
            if effective_to is not None and _parse_date(effective_to) is None:
                problems.append(
                    _record_error(record, "effective_to", "effective_to must be an ISO date")
                )
            start = _parse_date(fm.get("effective_from"))
            end = _parse_date(effective_to)
            if start and end and end < start:
                problems.append(
                    _record_error(record, "effective_to", "effective_to precedes effective_from")
                )
            problems.extend(
                _check_reference(
                    record,
                    "evidence",
                    by_id,
                    by_ref,
                    pinned=True,
                    many=True,
                )
            )

        elif kind == "source_connection":
            provider = str(fm.get("provider") or "")
            if not SLUG_RE.fullmatch(provider):
                problems.append(_record_error(record, "provider", "provider must be a lowercase slug"))
            problems.extend(
                _enum_field(record, "status", {"active", "stale", "requires_user", "closed"})
            )
            products, product_problems = _require_string_list(record, "products")
            problems.extend(product_problems)
            if len(products) != len(set(products)):
                problems.append(_record_error(record, "products", "products must be unique"))
            credential_locator = str(fm.get("credential_locator") or "")
            if not LOCATOR_RE.fullmatch(credential_locator):
                problems.append(
                    _record_error(
                        record,
                        "credential_locator",
                        "credential_locator must be a credential-plane locator",
                    )
                )
            sync_locator = fm.get("sync_state_locator")
            if sync_locator is not None and not LOCATOR_RE.fullmatch(str(sync_locator)):
                problems.append(
                    _record_error(
                        record,
                        "sync_state_locator",
                        "sync_state_locator must be a host-state locator",
                    )
                )
            consent = fm.get("consent")
            if not isinstance(consent, dict):
                problems.append(_record_error(record, "consent", "consent must be a map"))
            else:
                if str(consent.get("status") or "") not in {
                    "granted",
                    "expired",
                    "revoked",
                    "not_required",
                    "unknown",
                }:
                    problems.append(_record_error(record, "consent.status", "invalid consent status"))
                permissions = consent.get("permissions")
                if not isinstance(permissions, list) or not permissions or not all(
                    isinstance(item, str) and item for item in permissions
                ):
                    problems.append(
                        _record_error(
                            record,
                            "consent.permissions",
                            "consent.permissions must be a non-empty list",
                        )
                    )
                for field_name in ("valid_from", "valid_until"):
                    value = consent.get(field_name)
                    if value is not None and _parse_temporal(value) is None:
                        problems.append(
                            _record_error(
                                record, f"consent.{field_name}", f"consent.{field_name} must be ISO"
                            )
                        )

            coverage = fm.get("coverage")
            covered: set[str] = set()
            if not isinstance(coverage, list) or not coverage:
                problems.append(_record_error(record, "coverage", "coverage must be a non-empty list"))
            else:
                for index, item in enumerate(coverage):
                    prefix = f"coverage[{index}]"
                    if not isinstance(item, dict):
                        problems.append(_record_error(record, "coverage", f"{prefix} must be a map"))
                        continue
                    resource = str(item.get("resource") or "")
                    if not resource:
                        problems.append(_record_error(record, "coverage.resource", f"{prefix} needs resource"))
                    elif resource in covered:
                        problems.append(_record_error(record, "coverage.resource", f"duplicate resource {resource!r}"))
                    covered.add(resource)
                    status = str(item.get("status") or "")
                    if status not in {"complete", "partial", "unknown", "failed"}:
                        problems.append(_record_error(record, "coverage.status", f"{prefix} has invalid status"))
                    windows = {
                        field_name: _parse_date(item.get(field_name))
                        for field_name in (
                            "requested_from",
                            "requested_through",
                            "observed_from",
                            "observed_through",
                        )
                    }
                    if any(value is None for value in windows.values()):
                        problems.append(
                            _record_error(record, "coverage.window", f"{prefix} needs four bounded ISO dates")
                        )
                    limitations = item.get("limitations")
                    if not isinstance(limitations, list) or not all(
                        isinstance(value, str) and value for value in limitations
                    ):
                        problems.append(
                            _record_error(record, "coverage.limitations", f"{prefix}.limitations must be strings")
                        )
                        limitations = []
                    if status == "complete" and all(value is not None for value in windows.values()):
                        if windows["observed_from"] > windows["requested_from"] or windows[
                            "observed_through"
                        ] < windows["requested_through"]:
                            problems.append(
                                _record_error(
                                    record,
                                    "coverage.complete",
                                    f"{prefix} complete does not cover the requested window",
                                )
                            )
                        if limitations:
                            problems.append(
                                _record_error(
                                    record,
                                    "coverage.complete",
                                    f"{prefix} complete cannot retain limitations",
                                )
                            )
            missing_products = set(products) - covered
            if missing_products:
                problems.append(
                    _record_error(
                        record,
                        "coverage.products",
                        f"coverage missing declared products {sorted(missing_products)}",
                    )
                )
            for field_name in ("last_collected_at", "stale_after"):
                problems.extend(_iso_field(record, field_name, timestamp=True))
            collected = _parse_datetime(fm.get("last_collected_at"))
            stale = _parse_datetime(fm.get("stale_after"))
            if collected and stale and stale < collected:
                problems.append(_record_error(record, "stale_after", "stale_after precedes collection"))

        elif kind == "collection_receipt":
            collector = str(fm.get("collector") or "")
            if not ACTOR_RE.fullmatch(collector):
                problems.append(_record_error(record, "collector", "collector must be an actor id"))
            problems.extend(_required_string(record, "scope"))
            for field_name in ("started_at", "finished_at"):
                problems.extend(_iso_field(record, field_name, timestamp=True))
            started = _parse_datetime(fm.get("started_at"))
            finished = _parse_datetime(fm.get("finished_at"))
            if started and finished and finished < started:
                problems.append(_record_error(record, "finished_at", "finished_at precedes started_at"))
            surfaces = fm.get("surfaces")
            statuses: list[str] = []
            if not isinstance(surfaces, list) or not surfaces:
                problems.append(_record_error(record, "surfaces", "surfaces must be a non-empty list"))
            else:
                surface_ids: set[str] = set()
                for index, item in enumerate(surfaces):
                    prefix = f"surfaces[{index}]"
                    if not isinstance(item, dict):
                        problems.append(_record_error(record, "surfaces", f"{prefix} must be a map"))
                        continue
                    surface_id = str(item.get("id") or "")
                    if not surface_id or surface_id in surface_ids:
                        problems.append(
                            _record_error(record, "surfaces.id", f"{prefix}.id must be non-empty and unique")
                        )
                    surface_ids.add(surface_id)
                    status = str(item.get("status") or "")
                    if status not in {"complete", "partial", "unknown", "failed"}:
                        problems.append(_record_error(record, "surfaces.status", f"{prefix} has invalid status"))
                    else:
                        statuses.append(status)
                    count = item.get("observed_count")
                    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                        problems.append(
                            _record_error(
                                record,
                                "surfaces.observed_count",
                                f"{prefix}.observed_count must be a non-negative integer",
                            )
                        )
                    for field_name in ("produced", "limitations"):
                        value = item.get(field_name)
                        if not isinstance(value, list) or not all(
                            isinstance(entry, str) and entry for entry in value
                        ):
                            problems.append(
                                _record_error(
                                    record,
                                    f"surfaces.{field_name}",
                                    f"{prefix}.{field_name} must be a list of strings",
                                )
                            )
                    for produced in item.get("produced", []) if isinstance(item.get("produced"), list) else []:
                        if parse_pinned_ref(str(produced)) is None or produced not in by_ref:
                            problems.append(
                                _record_error(
                                    record,
                                    "surfaces.produced_ref",
                                    f"{prefix} produced ref {produced!r} is not a committed pinned ref",
                                )
                            )
                    source_connection = item.get("source_connection")
                    if source_connection is not None:
                        proxy = CommittedRecord(
                            path=record.path,
                            receipt_id=record.receipt_id,
                            kind=record.kind,
                            opff_id=record.opff_id,
                            revision=record.revision,
                            record_class=record.record_class,
                            recorded_at=record.recorded_at,
                            recorded_by=record.recorded_by,
                            supersedes=record.supersedes,
                            change_actor=record.change_actor,
                            writer_role=record.writer_role,
                            committed_by=record.committed_by,
                            frontmatter={"source_connection": source_connection},
                        )
                        problems.extend(
                            _check_reference(
                                proxy,
                                "source_connection",
                                by_id,
                                by_ref,
                                expected_kinds={"source_connection"},
                            )
                        )
            expected_overall = "complete"
            if "failed" in statuses:
                expected_overall = "failed"
            elif "unknown" in statuses:
                expected_overall = "unknown"
            elif "partial" in statuses:
                expected_overall = "partial"
            if statuses and fm.get("overall_status") != expected_overall:
                problems.append(
                    _record_error(
                        record,
                        "overall_status",
                        f"overall_status must be derived as {expected_overall!r}",
                    )
                )

        elif kind == "external_record":
            if not SLUG_RE.fullmatch(str(fm.get("source_system") or "")):
                problems.append(
                    _record_error(record, "source_system", "source_system must be a lowercase slug")
                )
            for field_name in ("external_id", "record_type", "source_status"):
                problems.extend(_required_string(record, field_name))
            problems.extend(_iso_field(record, "captured_at"))
            if fm.get("source_updated_at") is not None:
                problems.extend(_iso_field(record, "source_updated_at", optional=True))
            source_url = fm.get("source_url")
            if source_url is not None and not re.fullmatch(r"https://\S+", str(source_url)):
                problems.append(_record_error(record, "source_url", "source_url must use https"))
            if fm.get("subjects") is not None:
                problems.extend(
                    _check_reference(
                        record,
                        "subjects",
                        by_id,
                        by_ref,
                        many=True,
                        required=False,
                    )
                )
            problems.extend(_check_external_snapshot(record))

        elif kind == "account":
            problems.extend(
                _enum_field(record, "account_class", {"asset", "liability", "equity", "income", "expense"})
            )
            problems.extend(_enum_field(record, "status", {"open", "closed", "unknown"}))
            problems.extend(
                _check_reference(
                    record,
                    "owner",
                    by_id,
                    by_ref,
                    expected_kinds={"person", "household", "legal_entity"},
                )
            )
            if not CURRENCY_RE.fullmatch(str(fm.get("currency") or "")):
                problems.append(_record_error(record, "currency", "currency must be uppercase ISO 4217"))
            if fm.get("source_connection") is not None:
                problems.extend(
                    _check_reference(
                        record,
                        "source_connection",
                        by_id,
                        by_ref,
                        expected_kinds={"source_connection"},
                        required=False,
                    )
                )
            source = fm.get("source")
            if source is not None and (
                not isinstance(source, dict)
                or not str(source.get("provider") or "").strip()
                or not str(source.get("account_id") or "").strip()
            ):
                problems.append(_record_error(record, "source", "account source needs provider and account_id"))
            connection = by_id.get(str(fm.get("source_connection") or ""))
            if (
                connection is not None
                and isinstance(source, dict)
                and source.get("provider") != connection.frontmatter.get("provider")
            ):
                problems.append(
                    _record_error(record, "source.provider", "account provider differs from source_connection")
                )
            mask = fm.get("mask")
            if mask is not None and not re.fullmatch(r"[A-Za-z0-9]{1,4}", str(mask)):
                problems.append(_record_error(record, "mask", "mask must contain at most four trailing characters"))

        elif kind == "transaction_observation":
            problems.extend(
                _check_reference(
                    record,
                    "account",
                    by_id,
                    by_ref,
                    expected_kinds={"account"},
                )
            )
            problems.extend(
                _check_reference(
                    record,
                    "source_connection",
                    by_id,
                    by_ref,
                    expected_kinds={"source_connection"},
                )
            )
            source = fm.get("source")
            if not isinstance(source, dict):
                problems.append(_record_error(record, "source", "source must be a map"))
            else:
                for field_name in ("provider", "transaction_id"):
                    if not str(source.get(field_name) or "").strip():
                        problems.append(
                            _record_error(record, f"source.{field_name}", f"source.{field_name} is required")
                        )
                connection = by_id.get(str(fm.get("source_connection") or ""))
                if connection and source.get("provider") != connection.frontmatter.get("provider"):
                    problems.append(
                        _record_error(record, "source.provider", "source provider differs from source_connection")
                    )
            problems.extend(_enum_field(record, "state", {"pending", "posted", "reversed"}))
            for field_name in ("effective_at", "observed_at"):
                problems.extend(_iso_field(record, field_name))
            problems.extend(_check_money(record, fm.get("amount"), "amount"))
            problems.extend(_required_string(record, "description_raw"))
            if fm.get("description_fidelity") is not None:
                problems.extend(
                    _enum_field(
                        record,
                        "description_fidelity",
                        {"source_raw", "legacy_normalized"},
                    )
                )
            for field_name in ("pending_observation", "reverses"):
                if fm.get(field_name) is not None:
                    problems.extend(
                        _check_reference(
                            record,
                            field_name,
                            by_id,
                            by_ref,
                            expected_kinds={"transaction_observation"},
                            pinned=True,
                            required=False,
                        )
                    )
            forbidden = {
                "vendor",
                "category",
                "review",
                "categorization",
                "attribution",
                "postings",
                "rationale",
                "confidence",
            }
            present = sorted(field_name for field_name in forbidden if field_name in fm)
            if present:
                problems.append(
                    _record_error(
                        record,
                        "source_judgment_boundary",
                        f"transaction_observation contains judgment fields {present}",
                    )
                )

        elif kind == "vendor":
            problems.extend(_required_string(record, "canonical_name"))
            problems.extend(_enum_field(record, "status", {"observed", "active", "inactive"}))
            if fm.get("aliases") is not None:
                _aliases, alias_problems = _require_string_list(record, "aliases", required=False)
                problems.extend(alias_problems)
            if fm.get("legal_entity") is not None:
                problems.extend(
                    _check_reference(
                        record,
                        "legal_entity",
                        by_id,
                        by_ref,
                        expected_kinds={"legal_entity"},
                        required=False,
                    )
                )

        elif kind == "vendor_account":
            problems.extend(
                _check_reference(record, "vendor", by_id, by_ref, expected_kinds={"vendor"})
            )
            problems.extend(
                _check_reference(
                    record,
                    "owner",
                    by_id,
                    by_ref,
                    expected_kinds={"person", "legal_entity"},
                )
            )
            problems.extend(_enum_field(record, "status", {"observed", "active", "closed"}))
            problems.extend(_required_string(record, "account_locator"))
            problems.extend(
                _check_reference(record, "evidence", by_id, by_ref, pinned=True, many=True)
            )

        elif kind == "product":
            problems.extend(
                _check_reference(record, "vendor", by_id, by_ref, expected_kinds={"vendor"})
            )
            problems.extend(_required_string(record, "name"))
            problems.extend(
                _enum_field(record, "status", {"observed", "active", "inactive", "discontinued"})
            )
            problems.extend(
                _enum_field(
                    record,
                    "billing_model",
                    {"recurring", "usage", "one_time", "hybrid", "other"},
                )
            )
            problems.extend(
                _check_reference(record, "evidence", by_id, by_ref, pinned=True, many=True)
            )

        elif kind == "transaction_judgment":
            problems.extend(
                _check_reference(
                    record,
                    "transaction",
                    by_id,
                    by_ref,
                    expected_kinds={"transaction_observation"},
                    pinned=True,
                )
            )
            problems.extend(
                _enum_field(record, "review_status", {"unreconciled", "needs_human", "reconciled"})
            )
            if fm.get("vendor") is not None:
                problems.extend(
                    _check_reference(
                        record,
                        "vendor",
                        by_id,
                        by_ref,
                        expected_kinds={"vendor"},
                        required=False,
                    )
                )
            for field_name, expected_kinds in (
                ("vendor_account", {"vendor_account"}),
                ("product", {"product"}),
                ("agreement", {"agreement"}),
                ("invoice", {"invoice"}),
                ("for_entity", {"person", "legal_entity"}),
            ):
                if fm.get(field_name) is not None:
                    problems.extend(
                        _check_reference(
                            record,
                            field_name,
                            by_id,
                            by_ref,
                            expected_kinds=expected_kinds,
                            required=False,
                        )
                    )
            confidence = fm.get("confidence")
            if confidence is not None:
                number = _decimal(confidence)
                if number is None or number < 0 or number > 1:
                    problems.append(
                        _record_error(
                            record,
                            "confidence",
                            "confidence must be a quoted exact decimal from 0 through 1",
                        )
                    )
            problems.extend(_required_string(record, "rationale"))
            problems.extend(_iso_field(record, "decided_at", timestamp=True))
            if not ACTOR_RE.fullmatch(str(fm.get("decided_by") or "")):
                problems.append(_record_error(record, "decided_by", "decided_by must be an actor id"))
            problems.extend(
                _check_reference(
                    record,
                    "evidence",
                    by_id,
                    by_ref,
                    pinned=True,
                    many=True,
                )
            )
            forbidden = {"source", "amount", "effective_at", "observed_at", "description_raw"}
            present = sorted(field_name for field_name in forbidden if field_name in fm)
            if present:
                problems.append(
                    _record_error(
                        record,
                        "judgment_source_boundary",
                        f"transaction_judgment contains source fields {present}",
                    )
                )

        elif kind == "journal_entry":
            problems.extend(_iso_field(record, "effective_at"))
            problems.extend(
                _check_reference(
                    record,
                    "source_observations",
                    by_id,
                    by_ref,
                    expected_kinds={"transaction_observation"},
                    pinned=True,
                    many=True,
                )
            )
            postings = fm.get("postings")
            totals: dict[str, Decimal] = {}
            if not isinstance(postings, list) or len(postings) < 2:
                problems.append(_record_error(record, "postings", "postings needs at least two legs"))
            else:
                for index, posting in enumerate(postings):
                    if not isinstance(posting, dict):
                        problems.append(_record_error(record, "postings", f"postings[{index}] must be a map"))
                        continue
                    account = str(posting.get("account") or "")
                    target = by_id.get(account)
                    if target is None:
                        problems.append(
                            _record_error(record, "postings.account_ref", f"postings[{index}] account is missing")
                        )
                    elif target.kind != "account":
                        problems.append(
                            _record_error(record, "postings.account_kind", f"postings[{index}] target is not account")
                        )
                    amount = posting.get("amount")
                    money_problems = _check_money(record, amount, f"postings[{index}].amount")
                    problems.extend(money_problems)
                    if not money_problems and isinstance(amount, dict):
                        currency = str(amount["currency"])
                        number = _decimal(amount["value"])
                        assert number is not None
                        totals[currency] = totals.get(currency, Decimal(0)) + number
            for currency, total in totals.items():
                if total != 0:
                    problems.append(
                        _record_error(
                            record,
                            "postings_balance",
                            f"postings for {currency} sum to {total}, expected 0",
                        )
                    )

        elif kind == "agreement":
            problems.extend(
                _enum_field(
                    record,
                    "agreement_kind",
                    {
                        "subscription",
                        "membership",
                        "lease",
                        "service",
                        "insurance",
                        "loan",
                        "employment",
                        "other",
                    },
                )
            )
            problems.extend(
                _enum_field(record, "status", {"observed", "active", "paused", "ended", "disputed"})
            )
            problems.extend(
                _check_reference(
                    record,
                    "payer",
                    by_id,
                    by_ref,
                    expected_kinds={"person", "legal_entity"},
                )
            )
            problems.extend(
                _check_reference(
                    record,
                    "vendor",
                    by_id,
                    by_ref,
                    expected_kinds={"vendor"},
                )
            )
            if fm.get("vendor_account") is not None:
                problems.extend(
                    _check_reference(
                        record,
                        "vendor_account",
                        by_id,
                        by_ref,
                        expected_kinds={"vendor_account"},
                        required=False,
                    )
                )
            if fm.get("products") is not None:
                problems.extend(
                    _check_reference(
                        record,
                        "products",
                        by_id,
                        by_ref,
                        expected_kinds={"product"},
                        many=True,
                        required=False,
                    )
                )
            for field_name in ("started_at", "ended_at"):
                if fm.get(field_name) is not None:
                    problems.extend(_iso_field(record, field_name, optional=True))
            start = _parse_temporal(fm.get("started_at"))
            end = _parse_temporal(fm.get("ended_at"))
            if isinstance(start, date) and not isinstance(start, datetime) and isinstance(end, datetime):
                end = end.date()
            if isinstance(start, datetime) and isinstance(end, date) and not isinstance(end, datetime):
                start = start.date()
            if start and end and end < start:
                problems.append(_record_error(record, "ended_at", "ended_at precedes started_at"))
            if fm.get("expected_amount") is not None:
                problems.extend(_check_money(record, fm.get("expected_amount"), "expected_amount"))
            if fm.get("interval") is not None:
                problems.extend(_required_string(record, "interval"))
            problems.extend(
                _check_reference(
                    record,
                    "evidence",
                    by_id,
                    by_ref,
                    pinned=True,
                    many=True,
                )
            )

        elif kind == "obligation":
            problems.extend(
                _check_reference(
                    record,
                    "agreement",
                    by_id,
                    by_ref,
                    expected_kinds={"agreement"},
                )
            )
            problems.extend(
                _check_reference(
                    record,
                    "obligor",
                    by_id,
                    by_ref,
                    expected_kinds={"person", "legal_entity"},
                )
            )
            problems.extend(
                _check_reference(
                    record,
                    "obligee",
                    by_id,
                    by_ref,
                    expected_kinds={"vendor", "person", "legal_entity"},
                )
            )
            problems.extend(
                _enum_field(record, "obligation_kind", {"payment", "renewal", "notice", "filing", "service", "other"})
            )
            problems.extend(
                _enum_field(record, "status", {"expected", "due", "satisfied", "waived", "disputed"})
            )
            if fm.get("due_at") is not None:
                problems.extend(_iso_field(record, "due_at", optional=True))
            if fm.get("amount") is not None:
                problems.extend(_check_money(record, fm.get("amount"), "amount"))
            period = fm.get("period")
            if period is not None:
                if not isinstance(period, dict):
                    problems.append(_record_error(record, "period", "period must be a map"))
                else:
                    start = _parse_date(period.get("start"))
                    end = _parse_date(period.get("end"))
                    if start is None or end is None:
                        problems.append(_record_error(record, "period", "period needs ISO start and end dates"))
                    elif end < start:
                        problems.append(_record_error(record, "period", "period end precedes start"))
            problems.extend(
                _check_reference(
                    record,
                    "evidence",
                    by_id,
                    by_ref,
                    pinned=True,
                    many=True,
                )
            )

        elif kind == "invoice":
            problems.extend(
                _enum_field(
                    record,
                    "status",
                    {"observed", "issued", "paid", "void", "refunded", "disputed"},
                )
            )
            for field_name, expected_kinds in (
                ("vendor", {"vendor"}),
                ("vendor_account", {"vendor_account"}),
                ("payer", {"person", "legal_entity"}),
                ("agreement", {"agreement"}),
            ):
                problems.extend(
                    _check_reference(
                        record,
                        field_name,
                        by_id,
                        by_ref,
                        expected_kinds=expected_kinds,
                    )
                )
            problems.extend(_iso_field(record, "issued_at"))
            period = fm.get("billing_period")
            if not isinstance(period, dict):
                problems.append(_record_error(record, "billing_period", "billing_period must be a map"))
            else:
                start = _parse_date(period.get("start"))
                end = _parse_date(period.get("end"))
                if start is None or end is None:
                    problems.append(
                        _record_error(record, "billing_period", "billing_period needs ISO start and end")
                    )
                elif end < start:
                    problems.append(
                        _record_error(record, "billing_period", "billing_period end precedes start")
                    )
            source = fm.get("source")
            if not isinstance(source, dict) or not all(
                str(source.get(field_name) or "").strip()
                for field_name in ("provider", "invoice_id")
            ):
                problems.append(
                    _record_error(record, "source", "invoice source needs provider and invoice_id")
                )
            line_items = fm.get("line_items")
            line_total = Decimal(0)
            currency: str | None = None
            if not isinstance(line_items, list) or not line_items:
                problems.append(_record_error(record, "line_items", "line_items must be non-empty"))
            else:
                for index, item in enumerate(line_items):
                    if not isinstance(item, dict):
                        problems.append(
                            _record_error(record, "line_items", f"line_items[{index}] must be a map")
                        )
                        continue
                    if not str(item.get("description") or "").strip():
                        problems.append(
                            _record_error(record, "line_items.description", f"line_items[{index}] needs description")
                        )
                    product = by_id.get(str(item.get("product") or ""))
                    if product is None or product.kind != "product":
                        problems.append(
                            _record_error(record, "line_items.product", f"line_items[{index}] needs a product")
                        )
                    money_problems = _check_money(record, item.get("amount"), f"line_items[{index}].amount")
                    problems.extend(money_problems)
                    if not money_problems:
                        amount = item["amount"]
                        item_currency = str(amount["currency"])
                        if currency is not None and item_currency != currency:
                            problems.append(
                                _record_error(record, "invoice_currency", "invoice money must use one currency")
                            )
                        currency = currency or item_currency
                        number = _decimal(amount["value"])
                        assert number is not None
                        line_total += number
            totals: dict[str, Decimal] = {}
            for field_name in ("tax", "credits", "total"):
                money_problems = _check_money(record, fm.get(field_name), field_name)
                problems.extend(money_problems)
                if not money_problems:
                    money = fm[field_name]
                    if currency is not None and money["currency"] != currency:
                        problems.append(
                            _record_error(record, "invoice_currency", "invoice money must use one currency")
                        )
                    currency = currency or str(money["currency"])
                    number = _decimal(money["value"])
                    assert number is not None
                    totals[field_name] = number
            if set(totals) == {"tax", "credits", "total"} and (
                line_total + totals["tax"] - totals["credits"] != totals["total"]
            ):
                problems.append(
                    _record_error(record, "invoice_total", "total must equal line items plus tax minus credits")
                )
            problems.extend(
                _check_reference(record, "evidence", by_id, by_ref, pinned=True, many=True)
            )

        elif kind == "entitlement":
            problems.extend(
                _enum_field(record, "status", {"observed", "active", "suspended", "ended"})
            )
            for field_name, expected_kinds in (
                ("agreement", {"agreement"}),
                ("vendor_account", {"vendor_account"}),
                ("product", {"product"}),
                ("beneficiary", {"person", "legal_entity"}),
            ):
                problems.extend(
                    _check_reference(
                        record,
                        field_name,
                        by_id,
                        by_ref,
                        expected_kinds=expected_kinds,
                    )
                )
            if fm.get("features") is not None:
                _features, feature_problems = _require_string_list(
                    record, "features", required=False
                )
                problems.extend(feature_problems)
            problems.extend(
                _check_reference(record, "evidence", by_id, by_ref, pinned=True, many=True)
            )

        elif kind == "decision":
            problems.extend(
                _enum_field(
                    record,
                    "status",
                    {"proposed", "approved", "rejected", "executed", "superseded"},
                )
            )
            problems.extend(
                _enum_field(
                    record,
                    "action",
                    {"review", "cancel", "renegotiate", "consolidate", "switch", "dispute", "other"},
                )
            )
            problems.extend(_check_reference(record, "subjects", by_id, by_ref, many=True))
            problems.extend(_required_string(record, "reason"))
            if fm.get("decided_at") is not None:
                problems.extend(_iso_field(record, "decided_at", optional=True))
            decided_by = fm.get("decided_by")
            if decided_by is not None and not ACTOR_RE.fullmatch(str(decided_by)):
                problems.append(_record_error(record, "decided_by", "decided_by must be an actor id"))
            problems.extend(
                _check_reference(record, "evidence", by_id, by_ref, pinned=True, many=True)
            )

        elif kind == "todo":
            problems.extend(
                _enum_field(
                    record,
                    "status",
                    {"open", "blocked", "done", "cancelled", "superseded"},
                )
            )
            problems.extend(_enum_field(record, "priority", {"high", "medium", "low"}))
            for field_name in ("reason", "next_action"):
                problems.extend(_required_string(record, field_name))
            if not ACTOR_RE.fullmatch(str(fm.get("assigned_to") or "")):
                problems.append(_record_error(record, "assigned_to", "assigned_to must be an actor id"))
            if fm.get("due_at") is not None:
                problems.extend(_iso_field(record, "due_at", optional=True))
            if fm.get("subjects") is not None:
                problems.extend(
                    _check_reference(
                        record,
                        "subjects",
                        by_id,
                        by_ref,
                        many=True,
                        required=False,
                    )
                )
            if fm.get("blocked_by") is not None:
                problems.extend(
                    _check_reference(
                        record,
                        "blocked_by",
                        by_id,
                        by_ref,
                        expected_kinds={"todo"},
                        many=True,
                        required=False,
                    )
                )
            if fm.get("evidence") is not None:
                problems.extend(
                    _check_reference(
                        record,
                        "evidence",
                        by_id,
                        by_ref,
                        pinned=True,
                        many=True,
                        required=False,
                    )
                )
            if fm.get("external_refs") is not None:
                _refs, ref_problems = _require_string_list(
                    record, "external_refs", required=False
                )
                problems.extend(ref_problems)

        elif kind == "interview":
            problems.extend(
                _enum_field(record, "status", {"open", "paused", "completed", "abandoned"})
            )
            for field_name in ("purpose", "scope"):
                problems.extend(_required_string(record, field_name))
            for field_name in ("respondent", "interviewer"):
                if not ACTOR_RE.fullmatch(str(fm.get(field_name) or "")):
                    problems.append(_record_error(record, field_name, f"{field_name} must be an actor id"))
            problems.extend(
                _enum_field(record, "consent_status", {"pending", "granted", "withdrawn"})
            )
            problems.extend(
                _enum_field(record, "reuse_policy", {"durable", "durable_restricted"})
            )
            problems.extend(
                _check_reference(record, "subjects", by_id, by_ref, many=True)
            )
            if fm.get("related_records") is not None:
                problems.extend(
                    _check_reference(
                        record,
                        "related_records",
                        by_id,
                        by_ref,
                        many=True,
                        required=False,
                    )
                )

        elif kind == "interview_turn":
            problems.extend(
                _check_reference(
                    record,
                    "interview",
                    by_id,
                    by_ref,
                    expected_kinds={"interview"},
                )
            )
            sequence = fm.get("sequence")
            if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 1:
                problems.append(
                    _record_error(record, "sequence", "sequence must be a positive integer")
                )
            problems.extend(_enum_field(record, "turn_kind", {"question", "answer"}))
            actor = str(fm.get("actor") or "")
            if not ACTOR_RE.fullmatch(actor):
                problems.append(_record_error(record, "actor", "actor must be an actor id"))
            elif actor != record.recorded_by:
                problems.append(
                    _record_error(record, "actor", "turn actor must equal envelope recorded_by")
                )
            problems.extend(_required_string(record, "content"))
            problems.extend(
                _enum_field(
                    record,
                    "sensitivity",
                    {"personal", "restricted", "credential_pointer_only"},
                )
            )
            if fm.get("turn_kind") == "answer":
                problems.extend(
                    _check_reference(
                        record,
                        "responds_to",
                        by_id,
                        by_ref,
                        expected_kinds={"interview_turn"},
                        pinned=True,
                    )
                )
                problems.extend(_iso_field(record, "valid_from"))
            elif fm.get("responds_to") is not None:
                problems.append(
                    _record_error(record, "responds_to", "question turns cannot respond to another turn")
                )
            if fm.get("stale_after") is not None:
                problems.extend(_iso_field(record, "stale_after", optional=True))
            for field_name in ("targets", "claims"):
                if fm.get(field_name) is not None:
                    _values, field_problems = _require_string_list(
                        record, field_name, required=False
                    )
                    problems.extend(field_problems)

        elif kind == "interview_response":
            for field_name in ("interview_id", "question_id", "question_text"):
                problems.extend(_required_string(record, field_name))
            problems.extend(_check_reference(record, "subject", by_id, by_ref))
            for field_name in ("respondent", "recorder"):
                if not ACTOR_RE.fullmatch(str(fm.get(field_name) or "")):
                    problems.append(_record_error(record, field_name, f"{field_name} must be an actor id"))
            problems.extend(
                _enum_field(
                    record,
                    "status",
                    {"in_progress", "completed", "amended", "entered_in_error", "stopped"},
                )
            )
            problems.extend(_iso_field(record, "answered_at"))
            problems.extend(_iso_field(record, "valid_from"))
            if fm.get("stale_after") is not None:
                problems.extend(_iso_field(record, "stale_after", optional=True))
            answer = fm.get("answer")
            if not isinstance(answer, dict):
                problems.append(_record_error(record, "answer", "answer must be a typed map"))
            else:
                answer_type = str(answer.get("type") or "")
                value = answer.get("value")
                valid = {
                    "string": isinstance(value, str) and bool(value.strip()),
                    "boolean": isinstance(value, bool),
                    "date": _parse_date(value) is not None,
                    "decimal": _decimal(value) is not None,
                    "money": not _check_money(record, value, "answer.value"),
                    "reference": isinstance(value, str)
                    and (OPFF_ID_RE.fullmatch(value) is not None or parse_pinned_ref(value) is not None),
                }
                if answer_type not in valid or not valid[answer_type]:
                    problems.append(
                        _record_error(record, "answer", f"answer value is invalid for type {answer_type!r}")
                    )
            problems.extend(
                _enum_field(
                    record,
                    "sensitivity",
                    {"personal", "restricted", "credential_pointer_only"},
                )
            )

        elif kind == "lifecycle_event":
            # Structural lifecycle checks run in committed order in _fold_lifecycle.
            if not str(fm.get("reason") or "").strip():
                problems.append(_record_error(record, "reason", "lifecycle event needs reason"))

    latest_by_id: dict[str, CommittedRecord] = {}
    for record in records:
        latest_by_id[record.opff_id] = record
    for record in records:
        fm = record.frontmatter
        if record.kind == "agreement":
            vendor = str(fm.get("vendor") or "")
            vendor_account = latest_by_id.get(str(fm.get("vendor_account") or ""))
            if vendor_account and vendor_account.frontmatter.get("vendor") != vendor:
                problems.append(
                    _record_error(record, "vendor_account_vendor", "vendor_account belongs to another vendor")
                )
            for product_id in as_list(fm.get("products")):
                product = latest_by_id.get(str(product_id))
                if product and product.frontmatter.get("vendor") != vendor:
                    problems.append(
                        _record_error(record, "product_vendor", f"product {product_id} belongs to another vendor")
                    )
        elif record.kind == "invoice":
            vendor = str(fm.get("vendor") or "")
            vendor_account = latest_by_id.get(str(fm.get("vendor_account") or ""))
            if vendor_account and vendor_account.frontmatter.get("vendor") != vendor:
                problems.append(
                    _record_error(record, "vendor_account_vendor", "vendor_account belongs to another vendor")
                )
            agreement = latest_by_id.get(str(fm.get("agreement") or ""))
            if agreement:
                for field_name in ("vendor", "vendor_account", "payer"):
                    agreement_value = agreement.frontmatter.get(field_name)
                    if agreement_value is not None and agreement_value != fm.get(field_name):
                        problems.append(
                            _record_error(record, f"invoice_{field_name}", f"invoice {field_name} conflicts with agreement")
                        )
            for item in as_list(fm.get("line_items")):
                if not isinstance(item, dict):
                    continue
                product = latest_by_id.get(str(item.get("product") or ""))
                if product and product.frontmatter.get("vendor") != vendor:
                    problems.append(
                        _record_error(record, "invoice_product_vendor", "invoice product belongs to another vendor")
                    )
        elif record.kind == "entitlement":
            agreement = latest_by_id.get(str(fm.get("agreement") or ""))
            if agreement:
                agreement_account = agreement.frontmatter.get("vendor_account")
                if agreement_account is not None and agreement_account != fm.get("vendor_account"):
                    problems.append(
                        _record_error(record, "entitlement_vendor_account", "entitlement conflicts with agreement")
                    )
                products = as_list(agreement.frontmatter.get("products"))
                if products and fm.get("product") not in products:
                    problems.append(
                        _record_error(record, "entitlement_product", "entitlement product is outside agreement")
                    )
        elif record.kind == "transaction_judgment":
            vendor = str(fm.get("vendor") or "")
            vendor_account = latest_by_id.get(str(fm.get("vendor_account") or ""))
            product = latest_by_id.get(str(fm.get("product") or ""))
            agreement = latest_by_id.get(str(fm.get("agreement") or ""))
            invoice = latest_by_id.get(str(fm.get("invoice") or ""))
            for linked, rule in (
                (vendor_account, "judgment_vendor_account"),
                (product, "judgment_product"),
                (agreement, "judgment_agreement"),
                (invoice, "judgment_invoice"),
            ):
                if linked and vendor and linked.frontmatter.get("vendor") != vendor:
                    problems.append(
                        _record_error(record, rule, "transaction attribution crosses vendors")
                    )
            if agreement and fm.get("vendor_account") is not None:
                agreement_account = agreement.frontmatter.get("vendor_account")
                if agreement_account is not None and agreement_account != fm.get("vendor_account"):
                    problems.append(
                        _record_error(record, "judgment_vendor_account", "attribution conflicts with agreement")
                    )
            if invoice and fm.get("agreement") is not None and invoice.frontmatter.get(
                "agreement"
            ) != fm.get("agreement"):
                problems.append(
                    _record_error(record, "judgment_invoice", "invoice conflicts with attributed agreement")
                )
    seen_sequences: dict[tuple[str, int], str] = {}
    for record in latest_by_id.values():
        if record.kind != "interview_turn":
            continue
        fm = record.frontmatter
        interview_id = str(fm.get("interview") or "")
        sequence = fm.get("sequence")
        if isinstance(sequence, int) and not isinstance(sequence, bool) and sequence > 0:
            key = (interview_id, sequence)
            prior = seen_sequences.get(key)
            if prior is not None and prior != record.opff_id:
                problems.append(
                    _record_error(
                        record,
                        "interview_sequence",
                        f"sequence {sequence} is already used by {prior}",
                    )
                )
            seen_sequences[key] = record.opff_id
        if fm.get("turn_kind") != "answer":
            continue
        question = by_ref.get(str(fm.get("responds_to") or ""))
        if question is None:
            continue
        if question.frontmatter.get("turn_kind") != "question":
            problems.append(
                _record_error(record, "responds_to_kind", "answer must respond to a question turn")
            )
        if question.frontmatter.get("interview") != fm.get("interview"):
            problems.append(
                _record_error(record, "responds_to_interview", "answer and question must share an interview")
            )
        question_sequence = question.frontmatter.get("sequence")
        if (
            isinstance(sequence, int)
            and isinstance(question_sequence, int)
            and sequence <= question_sequence
        ):
            problems.append(
                _record_error(record, "responds_to_sequence", "answer sequence must follow its question")
            )

    by_object: dict[str, list[CommittedRecord]] = {}
    for record in records:
        by_object.setdefault(record.opff_id, []).append(record)
    for object_records in by_object.values():
        if not object_records:
            continue
        object_kind = object_records[0].kind
        if object_kind == "invoice":
            root_source = object_records[0].frontmatter.get("source")
            root_identity = (
                root_source.get("provider") if isinstance(root_source, dict) else None,
                root_source.get("invoice_id") if isinstance(root_source, dict) else None,
            )
            for revision in object_records[1:]:
                source = revision.frontmatter.get("source")
                identity = (
                    source.get("provider") if isinstance(source, dict) else None,
                    source.get("invoice_id") if isinstance(source, dict) else None,
                )
                if identity != root_identity:
                    problems.append(
                        _record_error(
                            revision,
                            "invoice_source_changed",
                            "invoice revision changed source provider or invoice_id",
                        )
                    )
            continue
        if object_kind != "transaction_observation":
            continue
        root = object_records[0]
        root_source = root.frontmatter.get("source")
        root_identity = (
            root.frontmatter.get("source_connection"),
            root_source.get("provider") if isinstance(root_source, dict) else None,
            root_source.get("transaction_id") if isinstance(root_source, dict) else None,
        )
        for revision in object_records[1:]:
            source = revision.frontmatter.get("source")
            identity = (
                revision.frontmatter.get("source_connection"),
                source.get("provider") if isinstance(source, dict) else None,
                source.get("transaction_id") if isinstance(source, dict) else None,
            )
            if identity != root_identity:
                problems.append(
                    _record_error(
                        revision,
                        "transaction_source_changed",
                        "transaction revision changed source connection, provider, or transaction_id",
                    )
                )

    for record in records:
        if record.kind != "lifecycle_event" or record.writer_role != "import":
            continue
        subject = by_id.get(str(record.frontmatter.get("subject") or ""))
        if (
            subject is None
            or subject.record_class != "source"
            or record.frontmatter.get("action") != "removed"
            or record.frontmatter.get("cause") != "source_removed"
        ):
            problems.append(
                _record_error(
                    record,
                    "import_lifecycle_acl",
                    "import lifecycle events may only remove source records with cause source_removed",
                )
            )
        if record.frontmatter.get("source_connection") is None:
            problems.append(
                _record_error(
                    record,
                    "source_connection",
                    "import lifecycle event requires source_connection",
                )
            )
        else:
            problems.extend(
                _check_reference(
                    record,
                    "source_connection",
                    by_id,
                    by_ref,
                    expected_kinds={"source_connection"},
                )
            )

    return problems


def _validate_revision_graphs(
    records: list[CommittedRecord],
) -> tuple[dict[str, LogicalObjectState], list[RevisionProblem]]:
    problems: list[RevisionProblem] = []
    # Commit positions follow change-chain add order (records is already ordered).
    commit_pos: dict[tuple[str, str], int] = {}
    by_object: dict[str, list[CommittedRecord]] = {}
    for index, record in enumerate(records):
        commit_pos[(record.opff_id, record.revision)] = index
        by_object.setdefault(record.opff_id, []).append(record)

    objects: dict[str, LogicalObjectState] = {}
    for opff_id, object_records in sorted(by_object.items()):
        revisions: dict[str, CommittedRecord] = {}
        for record in object_records:
            if record.revision in revisions:
                problems.append(
                    _err(
                        "revision_duplicate",
                        f"{opff_id}: revision {record.revision} appears more than once",
                    )
                )
                continue
            revisions[record.revision] = record

        if not revisions:
            continue

        classes = {record.record_class for record in revisions.values()}
        kinds = {record.kind for record in revisions.values()}
        if len(classes) != 1:
            problems.append(
                _err(
                    "revision_record_class",
                    f"{opff_id}: incompatible record_class values across revisions: {sorted(classes)}",
                )
            )
        if len(kinds) != 1:
            problems.append(
                _err(
                    "revision_kind",
                    f"{opff_id}: incompatible kind values across revisions: {sorted(kinds)}",
                )
            )

        parent_of: dict[str, str | None] = {}
        children_of: dict[str, list[str]] = {rev: [] for rev in revisions}
        roots: list[str] = []
        for rev, record in revisions.items():
            if record.supersedes is None:
                parent_of[rev] = None
                roots.append(rev)
                continue
            pinned = parse_pinned_ref(record.supersedes)
            if pinned is None:
                # Envelope validation should have caught this; fail closed.
                problems.append(
                    _err(
                        "supersedes_pin",
                        f"{record.path}: supersedes is not a pinned revision ref",
                    )
                )
                continue
            parent_id, parent_rev = pinned
            if parent_id != opff_id:
                problems.append(
                    _err(
                        "supersedes_cross_object",
                        f"{record.path}: supersedes {record.supersedes} crosses logical object {opff_id}",
                    )
                )
                continue
            if parent_rev not in revisions:
                problems.append(
                    _err(
                        "supersedes_missing",
                        f"{record.path}: predecessor revision {parent_rev} is missing for {opff_id}",
                    )
                )
                continue
            # supersedes names an already-committed prior revision only.
            parent_pos = commit_pos[(opff_id, parent_rev)]
            child_pos = commit_pos[(opff_id, rev)]
            if parent_pos >= child_pos:
                problems.append(
                    _err(
                        "supersedes_order",
                        f"{record.path}: supersedes {record.supersedes} but predecessor "
                        f"was committed at or after this revision in change-chain order",
                    )
                )
                continue
            parent_of[rev] = parent_rev
            children_of[parent_rev].append(rev)

        if len(roots) != 1:
            problems.append(
                _err(
                    "revision_root",
                    f"{opff_id}: expected exactly one root revision, found {len(roots)}",
                )
            )

        # Tips: revisions that no other revision of this object supersedes.
        superseded: set[str] = {
            parent for parent in parent_of.values() if parent is not None
        }
        tips = sorted(set(revisions) - superseded)
        if len(tips) != 1:
            problems.append(
                _err(
                    "revision_fork",
                    f"{opff_id}: expected exactly one active tip, found {len(tips)}: {tips}",
                )
            )

        # Cycle / disconnected detection by walking each revision to a root.
        for rev in revisions:
            seen: set[str] = set()
            current: str | None = rev
            while current is not None:
                if current in seen:
                    problems.append(
                        _err(
                            "revision_cycle",
                            f"{opff_id}: revision cycle includes {current}",
                        )
                    )
                    break
                seen.add(current)
                current = parent_of.get(current)

        # Only build object state when the graph is a single-root single-tip chain.
        if len(roots) == 1 and len(tips) == 1 and len(classes) == 1 and len(kinds) == 1:
            tip = tips[0]
            root = roots[0]
            objects[opff_id] = LogicalObjectState(
                opff_id=opff_id,
                record_class=next(iter(classes)),
                kind=next(iter(kinds)),
                root_revision=root,
                tip_revision=tip,
                paths=[record.path for record in object_records],
            )

    return objects, problems


def _register_revision_tip(
    tips: dict[str, str],
    parents: dict[str, dict[str, str | None]],
    record: CommittedRecord,
) -> None:
    """Track the unique unsuperseded tip for a logical object as records arrive."""
    parent_rev: str | None = None
    if record.supersedes is not None:
        pinned = parse_pinned_ref(record.supersedes)
        if pinned is not None and pinned[0] == record.opff_id:
            parent_rev = pinned[1]
    object_parents = parents.setdefault(record.opff_id, {})
    object_parents[record.revision] = parent_rev
    superseded = {parent for parent in object_parents.values() if parent is not None}
    unsuperseded = sorted(set(object_parents) - superseded)
    # Only expose a tip when the partial graph is unambiguous.
    if len(unsuperseded) == 1:
        tips[record.opff_id] = unsuperseded[0]
    elif record.opff_id in tips and tips[record.opff_id] not in unsuperseded:
        del tips[record.opff_id]


def _fold_lifecycle(
    records: list[CommittedRecord],
    objects: dict[str, LogicalObjectState],
) -> list[RevisionProblem]:
    """Apply lifecycle_event records in committed order onto object state."""
    problems: list[RevisionProblem] = []

    # Tips evolve only via revision records already loaded in chain order.
    # expected_revision must match the subject's unique tip at fold time.
    known_tips: dict[str, str] = {}
    parents: dict[str, dict[str, str | None]] = {}
    known_kinds: dict[str, str] = {}
    lifecycle_state: dict[str, str] = {}
    surviving_of: dict[str, str | None] = {}

    def ensure_subject_seen(opff_id: str) -> None:
        if opff_id not in lifecycle_state:
            lifecycle_state[opff_id] = "active"
            surviving_of[opff_id] = None

    for record in records:
        if record.kind != LIFECYCLE_KIND:
            _register_revision_tip(known_tips, parents, record)
            known_kinds[record.opff_id] = record.kind
            ensure_subject_seen(record.opff_id)
            # Content append does not implicitly restore (design).
            continue

        # Lifecycle events are themselves operation records with their own ids.
        _register_revision_tip(known_tips, parents, record)
        known_kinds[record.opff_id] = record.kind
        ensure_subject_seen(record.opff_id)

        fm = record.frontmatter
        if record.record_class != "operation":
            problems.append(
                _err(
                    "lifecycle_record_class",
                    f"{record.path}: lifecycle_event record_class must be operation",
                )
            )

        action = _require_string(fm, "action")
        if action is None or action not in LIFECYCLE_ACTIONS:
            problems.append(
                _err(
                    "lifecycle_action",
                    f"{record.path}: action must be one of {sorted(LIFECYCLE_ACTIONS)}",
                )
            )
            continue

        subject = _require_string(fm, "subject")
        if subject is None or not OPFF_ID_RE.fullmatch(subject):
            problems.append(
                _err(
                    "lifecycle_subject",
                    f"{record.path}: subject must be a bare logical opff_id",
                )
            )
            continue

        expected_raw = _require_string(fm, "expected_revision")
        if expected_raw is None:
            problems.append(
                _err(
                    "lifecycle_expected_revision",
                    f"{record.path}: expected_revision must pin the subject's active tip",
                )
            )
            continue
        pinned = parse_pinned_ref(expected_raw)
        if pinned is None:
            problems.append(
                _err(
                    "lifecycle_expected_revision",
                    f"{record.path}: expected_revision must be pinned opff_id@revision",
                )
            )
            continue
        expected_id, expected_rev = pinned
        if expected_id != subject:
            problems.append(
                _err(
                    "lifecycle_expected_revision",
                    f"{record.path}: expected_revision id {expected_id} does not match subject {subject}",
                )
            )
            continue

        if subject not in known_tips:
            problems.append(
                _err(
                    "lifecycle_subject_unknown",
                    f"{record.path}: subject {subject} has no unique committed tip yet",
                )
            )
            continue

        # Lifecycle events must not target other lifecycle_event objects until
        # that authority is specified. Fail closed.
        if known_kinds.get(subject) == LIFECYCLE_KIND:
            problems.append(
                _err(
                    "lifecycle_subject_kind",
                    f"{record.path}: subject {subject} is a lifecycle_event; nesting is undefined",
                )
            )
            continue

        ensure_subject_seen(subject)
        current_tip = known_tips[subject]
        if expected_rev != current_tip:
            problems.append(
                _err(
                    "lifecycle_stale",
                    f"{record.path}: expected_revision {expected_raw} is stale; "
                    f"active tip is {subject}@{current_tip}",
                )
            )
            continue

        state = lifecycle_state[subject]

        if action == "removed":
            if state != "active":
                problems.append(
                    _err(
                        "lifecycle_transition",
                        f"{record.path}: cannot remove {subject} from state {state}",
                    )
                )
                continue
            lifecycle_state[subject] = "removed"

        elif action == "voided":
            if state != "active":
                problems.append(
                    _err(
                        "lifecycle_transition",
                        f"{record.path}: cannot void {subject} from state {state}",
                    )
                )
                continue
            lifecycle_state[subject] = "voided"

        elif action == "restored":
            # Design: restore a previously removed object. Fail closed for voided/merged.
            if state != "removed":
                problems.append(
                    _err(
                        "lifecycle_transition",
                        f"{record.path}: cannot restore {subject} from state {state}; "
                        "only removed objects may be restored",
                    )
                )
                continue
            lifecycle_state[subject] = "active"

        elif action == "merged":
            if state != "active":
                problems.append(
                    _err(
                        "lifecycle_transition",
                        f"{record.path}: cannot merge {subject} from state {state}",
                    )
                )
                continue
            surviving_value = _require_string(fm, "surviving")
            if surviving_value is None or not OPFF_ID_RE.fullmatch(surviving_value):
                problems.append(
                    _err(
                        "lifecycle_surviving",
                        f"{record.path}: merged requires surviving logical opff_id",
                    )
                )
                continue
            if surviving_value == subject:
                problems.append(
                    _err(
                        "lifecycle_surviving",
                        f"{record.path}: surviving must differ from subject",
                    )
                )
                continue
            if surviving_value not in known_tips:
                problems.append(
                    _err(
                        "lifecycle_surviving",
                        f"{record.path}: surviving {surviving_value} has no committed revision",
                    )
                )
                continue
            ensure_subject_seen(surviving_value)
            if lifecycle_state[surviving_value] != "active":
                problems.append(
                    _err(
                        "lifecycle_surviving",
                        f"{record.path}: surviving {surviving_value} is not active "
                        f"(state={lifecycle_state[surviving_value]})",
                    )
                )
                continue
            lifecycle_state[subject] = "merged"
            surviving_of[subject] = surviving_value

        if subject in objects:
            objects[subject].lifecycle = lifecycle_state[subject]
            objects[subject].surviving = surviving_of.get(subject)

    for opff_id, state in objects.items():
        if opff_id in lifecycle_state:
            state.lifecycle = lifecycle_state[opff_id]
            state.surviving = surviving_of.get(opff_id)
        if opff_id in known_tips:
            state.tip_revision = known_tips[opff_id]

    return problems


def validate_revision_pack(
    pack: str | Path, *, expected_head: str | None = None
) -> RevisionReport:
    """Validate envelopes, revision graphs, and lifecycle fold for a pack."""
    pack_path = Path(pack).expanduser()
    report = RevisionReport(pack=pack_path)

    chain = validate_change_chain(pack_path, expected_head=expected_head)
    report.chain = chain
    report.pack = chain.pack

    chain_problems = _chain_errors_block_fold(chain)
    report.problems.extend(chain_problems)

    # Fail closed before reading any canonical record when the chain is invalid.
    # A rejected symlink, hash mismatch, missing/mismatched anchor, or any other
    # chain error must not produce records/objects/active_projection.
    if chain.errors:
        return report

    # Without a complete ordered inventory, revision authority is unproven.
    if not chain.ordered_adds:
        report.problems.append(
            _err(
                "chain_inventory",
                "no ordered committed inventory; cannot validate revision graph",
            )
        )
        return report

    records: list[CommittedRecord] = []
    for relative, _digest, ref, receipt_id in chain.ordered_adds:
        path = report.pack / relative
        try:
            text = path.read_text(encoding="utf-8", errors="strict")
        except (OSError, UnicodeError) as exc:
            report.problems.append(_err("record_read", f"{relative}: {exc}"))
            continue
        record, envelope_problems = _parse_envelope(
            relative,
            receipt_id,
            chain.receipt_metadata.get(receipt_id, {}),
            text,
        )
        report.problems.extend(envelope_problems)
        if record is None:
            continue
        expected_ref = f"{record.opff_id}@{record.revision}"
        if ref != expected_ref:
            report.problems.append(
                _err(
                    "receipt_ref_mismatch",
                    f"{relative}: receipt ref {ref!r} does not match {expected_ref}",
                )
            )
        records.append(record)

    report.records = records
    objects, graph_problems = _validate_revision_graphs(records)
    report.problems.extend(graph_problems)
    report.objects = objects

    report.problems.extend(_validate_core_contract(records))

    # Only fold lifecycle when the revision graph produced object states for
    # all non-lifecycle records without structural errors that leave objects out.
    lifecycle_problems = _fold_lifecycle(records, objects)
    report.problems.extend(lifecycle_problems)

    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m opff.revision", description=__doc__)
    parser.add_argument("pack", type=Path)
    anchor = parser.add_mutually_exclusive_group()
    anchor.add_argument("--expected-head")
    anchor.add_argument("--expected-head-file", type=Path)
    args = parser.parse_args(argv)

    expected_head = args.expected_head
    if args.expected_head_file is not None:
        try:
            expected_head = args.expected_head_file.read_text(encoding="ascii").strip()
        except (OSError, UnicodeError) as exc:
            print(f"error expected_head_file: {exc}")
            return 2

    report = validate_revision_pack(args.pack, expected_head=expected_head)
    for problem in report.problems:
        print(f"{problem.level} {problem.rule}: {problem.detail}")
    active = report.active_projection
    print(
        f"records={len(report.records)} objects={len(report.objects)} "
        f"active={len(active)} errors={len(report.errors)}"
    )
    if active:
        print("active_projection:")
        for opff_id in sorted(active):
            state = active[opff_id]
            print(f"  {state.tip_ref} ({state.kind}/{state.record_class})")
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
