"""Rebuild deterministic, bounded read views from committed OPFF records."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .revision import CORE_CONTRACT, RevisionProblem, validate_revision_pack
from .validate import as_list


IDENTITY_KINDS = {"household", "person", "address", "legal_entity", "ownership_interest"}
OBLIGATION_KINDS = {"agreement", "obligation", "invoice", "entitlement"}
ATLAS_SYSTEM_KINDS = {"household", "person", "legal_entity"}
ATLAS_PROJECTION_SCHEMA = "opff-atlas-projection-1"


@dataclass
class Projection:
    pack: Path
    head: str
    as_of: datetime
    records: dict[str, dict[str, Any]] = field(default_factory=dict)
    ordered_adds: list[tuple[str, str, str, str]] = field(default_factory=list)
    ordered_receipts: list[str] = field(default_factory=list)


@dataclass
class ProjectionReport:
    pack: Path
    projection: Projection | None = None
    problems: list[RevisionProblem] = field(default_factory=list)

    @property
    def errors(self) -> list[RevisionProblem]:
        return [problem for problem in self.problems if problem.level == "error"]


def _timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or "T" not in value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def build_projection(
    pack: str | Path,
    *,
    expected_head: str,
    as_of: datetime | None = None,
) -> ProjectionReport:
    revision = validate_revision_pack(pack, expected_head=expected_head)
    report = ProjectionReport(pack=revision.pack, problems=list(revision.problems))
    if revision.errors or revision.chain is None or revision.chain.head is None:
        return report

    now = as_of or datetime.now(timezone.utc)
    if now.tzinfo is None:
        report.problems.append(
            RevisionProblem("error", "projection_as_of", "projection as_of must include a timezone")
        )
        return report

    by_ref = {
        f"{record.opff_id}@{record.revision}": record
        for record in revision.records
    }
    active: dict[str, dict[str, Any]] = {}
    for opff_id, state in revision.active_projection.items():
        record = by_ref.get(state.tip_ref)
        if record is None:
            report.problems.append(
                RevisionProblem("error", "projection_tip", f"active tip is missing: {state.tip_ref}")
            )
            continue
        active[opff_id] = {
            "opff_id": record.opff_id,
            "revision": record.revision,
            "kind": record.kind,
            "record_class": record.record_class,
            "path": record.path,
            "frontmatter": dict(record.frontmatter),
        }
    if report.errors:
        return report

    report.projection = Projection(
        pack=revision.pack,
        head=revision.chain.head,
        as_of=now,
        records=active,
        ordered_adds=list(revision.chain.ordered_adds),
        ordered_receipts=list(revision.chain.ordered_receipts),
    )
    return report


def _bounded(items: list[dict[str, Any]], limit: int) -> dict[str, Any]:
    ordered = sorted(items, key=lambda item: (str(item.get("kind", "")), str(item.get("opff_id", ""))))
    return {
        "items": ordered[:limit],
        "total": len(ordered),
        "truncated": len(ordered) > limit,
    }


def _public_record(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "opff_id": record["opff_id"],
        "revision": record["revision"],
        "kind": record["kind"],
        "record_class": record["record_class"],
        "path": record["path"],
        "data": record["frontmatter"],
    }


def _atlas_item(record: dict[str, Any], role: str) -> dict[str, Any]:
    item = {
        "opff_id": record["opff_id"],
        "revision": record["revision"],
        "source_kind": record["kind"],
        "presentation_role": role,
    }
    title = record["frontmatter"].get("title")
    if isinstance(title, str) and title:
        item["label"] = title
    return item


def _atlas_snapshot(projection: Projection, limit: int) -> dict[str, Any]:
    """Derive presentation-only Atlas objects from validated active records."""

    records = list(projection.records.values())
    face = next((record for record in records if record["kind"] == "household"), None)
    if face is None or CORE_CONTRACT not in as_list(face["frontmatter"].get("contracts")):
        raise ValueError(f"atlas projection requires {CORE_CONTRACT}")

    payer_ids: set[str] = set()
    for record in records:
        fm = record["frontmatter"]
        field = {
            "account": "owner",
            "agreement": "payer",
            "obligation": "obligor",
            "invoice": "payer",
        }.get(record["kind"])
        if field and isinstance(fm.get(field), str):
            payer_ids.add(fm[field])

    systems: list[dict[str, Any]] = []
    for record in records:
        if record["kind"] not in ATLAS_SYSTEM_KINDS or record["opff_id"] not in payer_ids:
            continue
        item = _atlas_item(record, "solar_system")
        fm = record["frontmatter"]
        label: Any = None
        if record["kind"] == "person" and isinstance(fm.get("name"), dict):
            label = fm["name"].get("display")
        elif record["kind"] == "legal_entity":
            label = fm.get("registered_name")
        if isinstance(label, str) and label:
            item["label"] = label
        if isinstance(fm.get("status"), str):
            item["status"] = fm["status"]
        systems.append(item)

    moons: list[dict[str, Any]] = []
    agreements_without_expected_economics = 0
    for record in records:
        if record["kind"] != "agreement":
            continue
        fm = record["frontmatter"]
        amount = fm.get("expected_amount")
        interval = fm.get("interval")
        if not isinstance(amount, dict) or not isinstance(interval, str):
            agreements_without_expected_economics += 1
            continue
        item = _atlas_item(record, "moon")
        item.update(
            {
                "system_opff_id": fm["payer"],
                "status": fm["status"],
                "agreement_kind": fm["agreement_kind"],
                "expected_amount": {
                    "value": amount["value"],
                    "currency": amount["currency"],
                },
                "interval": interval,
            }
        )
        if interval == "monthly":
            item["display_monthly_amount"] = dict(item["expected_amount"])
        moons.append(item)

    return {
        "schema": ATLAS_PROJECTION_SCHEMA,
        "authority": "derived_read_only",
        "write_target": False,
        "source_head": projection.head,
        "limit": limit,
        "systems": _bounded(systems, limit),
        "moons": _bounded(moons, limit),
        "unavailable": {
            "sun": "core records do not define a bounded cash-flow aggregate",
            "planets": "opff-vnext-core-1 has no validated category record kind",
            "kuiper_belt": "complete uncategorized membership requires validated category targets",
        },
        "omitted": {
            "agreements_without_expected_economics": agreements_without_expected_economics,
        },
    }


def query_projection(
    projection: Projection,
    surface: str,
    *,
    limit: int = 100,
    since_head: str | None = None,
) -> dict[str, Any]:
    if limit < 1 or limit > 1000:
        raise ValueError("limit must be from 1 through 1000")
    records = list(projection.records.values())

    if surface == "pack":
        face = next((record for record in records if record["kind"] == "household"), None)
        counts = Counter(record["kind"] for record in records)
        return {
            "pack_id": face["opff_id"] if face else None,
            "head": projection.head,
            "anchor_status": "matched",
            "revision_validation": "passed",
            "as_of": projection.as_of.isoformat(),
            "contracts": as_list(face["frontmatter"].get("contracts")) if face else [],
            "active_record_count": len(records),
            "counts_by_kind": dict(sorted(counts.items())),
        }

    if surface == "identity":
        return _bounded(
            [_public_record(record) for record in records if record["kind"] in IDENTITY_KINDS],
            limit,
        )

    if surface == "obligations":
        return _bounded(
            [_public_record(record) for record in records if record["kind"] in OBLIGATION_KINDS],
            limit,
        )

    if surface == "open_work":
        open_items: list[dict[str, Any]] = []
        answered_turns = {
            str(record["frontmatter"].get("responds_to"))
            for record in records
            if record["kind"] == "interview_turn"
            and record["frontmatter"].get("turn_kind") == "answer"
        }
        for record in records:
            fm = record["frontmatter"]
            kind = record["kind"]
            reason: str | None = None
            if kind == "transaction_judgment" and fm.get("review_status") != "reconciled":
                reason = f"review_status={fm.get('review_status')}"
            elif kind == "todo" and fm.get("status") in {"open", "blocked"}:
                reason = f"status={fm.get('status')}"
            elif kind == "decision" and fm.get("status") == "proposed":
                reason = f"status={fm.get('status')}"
            elif kind == "interview" and fm.get("status") in {"open", "paused"}:
                reason = f"status={fm.get('status')}"
            elif (
                kind == "interview_turn"
                and fm.get("turn_kind") == "question"
                and f"{record['opff_id']}@{record['revision']}" not in answered_turns
            ):
                reason = "unanswered interview question"
            elif kind == "interview_response" and fm.get("status") == "in_progress":
                reason = "interview response is in progress"
            if reason:
                item = _public_record(record)
                item["open_reason"] = reason
                open_items.append(item)
        return _bounded(open_items, limit)

    if surface == "rules":
        face = next((record for record in records if record["kind"] == "household"), None)
        active_rules = [
            _public_record(record)
            for record in records
            if record["kind"] in {"rule", "categorization_rule"}
            and record["frontmatter"].get("status", "active") == "active"
        ]
        bounded = _bounded(active_rules, limit)
        bounded["policy"] = as_list(face["frontmatter"].get("policy")) if face else []
        return bounded

    if surface == "sources":
        sources: list[dict[str, Any]] = []
        for record in records:
            fm = record["frontmatter"]
            if record["kind"] == "source_connection":
                stale_after = _timestamp(fm.get("stale_after"))
                coverage = fm.get("coverage") if isinstance(fm.get("coverage"), list) else []
                incomplete = [
                    item.get("resource")
                    for item in coverage
                    if isinstance(item, dict) and item.get("status") != "complete"
                ]
                item = _public_record(record)
                item["freshness"] = "stale" if stale_after and stale_after <= projection.as_of else "current"
                item["incomplete_resources"] = incomplete
                sources.append(item)
            elif record["kind"] == "collection_receipt" and fm.get("overall_status") != "complete":
                item = _public_record(record)
                data = dict(item["data"])
                data["surfaces"] = [
                    {
                        key: value
                        for key, value in surface.items()
                        if key != "produced"
                    }
                    | {"produced_count": len(as_list(surface.get("produced")))}
                    for surface in as_list(fm.get("surfaces"))
                    if isinstance(surface, dict)
                ]
                item["data"] = data
                item["freshness"] = "collection_incomplete"
                sources.append(item)
        return _bounded(sources, limit)

    if surface == "atlas":
        return _atlas_snapshot(projection, limit)

    if surface == "recent_changes":
        receipts = projection.ordered_receipts
        if since_head is None:
            selected = {receipts[-1]} if receipts else set()
            basis = "latest_receipt"
        else:
            if since_head not in receipts:
                raise ValueError("since_head is not in the committed receipt chain")
            selected = set(receipts[receipts.index(since_head) + 1 :])
            basis = since_head
        items = [
            {
                "path": path,
                "sha256": digest,
                "ref": ref,
                "receipt": receipt,
            }
            for path, digest, ref, receipt in projection.ordered_adds
            if receipt in selected
        ]
        result = _bounded(items, limit)
        result["since"] = basis
        result["head"] = projection.head
        return result

    raise ValueError(
        "surface must be pack, identity, obligations, open_work, rules, sources, "
        "recent_changes, or atlas"
    )


def boot_snapshot(
    projection: Projection,
    *,
    limit: int = 100,
    since_head: str | None = None,
) -> dict[str, Any]:
    return {
        "pack": query_projection(projection, "pack", limit=limit),
        "identity": query_projection(projection, "identity", limit=limit),
        "obligations": query_projection(projection, "obligations", limit=limit),
        "open_work": query_projection(projection, "open_work", limit=limit),
        "rules": query_projection(projection, "rules", limit=limit),
        "sources": query_projection(projection, "sources", limit=limit),
        "recent_changes": query_projection(
            projection,
            "recent_changes",
            limit=limit,
            since_head=since_head,
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m opff.projection", description=__doc__)
    parser.add_argument("pack", type=Path)
    parser.add_argument("--expected-head", required=True)
    parser.add_argument(
        "--surface",
        default="boot",
        choices=[
            "boot",
            "pack",
            "identity",
            "obligations",
            "open_work",
            "rules",
            "sources",
            "recent_changes",
            "atlas",
        ],
    )
    parser.add_argument("--since-head")
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args(argv)

    report = build_projection(args.pack, expected_head=args.expected_head)
    if report.errors or report.projection is None:
        for problem in report.errors:
            print(f"error {problem.rule}: {problem.detail}")
        return 1
    try:
        result = (
            boot_snapshot(report.projection, limit=args.limit, since_head=args.since_head)
            if args.surface == "boot"
            else query_projection(
                report.projection,
                args.surface,
                limit=args.limit,
                since_head=args.since_head,
            )
        )
    except ValueError as exc:
        print(f"error query: {exc}")
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
