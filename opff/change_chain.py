"""Validate an append-only OPFF vNext change inventory."""

from __future__ import annotations

import argparse
import hashlib
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from .validate import parse_frontmatter


SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
DERIVED_DIRS = {"projections"}


@dataclass(frozen=True)
class ChainProblem:
    level: str
    rule: str
    detail: str


@dataclass
class ChangeChainReport:
    pack: Path
    head: str | None = None
    receipt_count: int = 0
    canonical_file_count: int = 0
    problems: list[ChainProblem] = field(default_factory=list)
    # Receipt ids from genesis to tip when the chain is a single connected path.
    ordered_receipts: list[str] = field(default_factory=list)
    # Committed adds in chain order: (path, sha256, ref, receipt_id).
    ordered_adds: list[tuple[str, str, str, str]] = field(default_factory=list)
    # path -> (sha256, receipt_id) for the committed inventory.
    inventory: dict[str, tuple[str, str]] = field(default_factory=dict)
    # Receipt authority metadata keyed by receipt id.
    receipt_metadata: dict[str, dict[str, str]] = field(default_factory=dict)

    @property
    def errors(self) -> list[ChainProblem]:
        return [problem for problem in self.problems if problem.level == "error"]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_canonical_path(value: Any) -> str | None:
    if not isinstance(value, str) or not value or "\\" in value:
        return None
    path = PurePosixPath(value)
    if path.is_absolute() or path.as_posix() != value or ".." in path.parts:
        return None
    if not path.parts or path.parts[0] in {"changes", *DERIVED_DIRS}:
        return None
    return value


def validate_change_chain(
    pack: str | Path, *, expected_head: str | None = None
) -> ChangeChainReport:
    raw_pack = Path(pack).expanduser()
    report = ChangeChainReport(pack=raw_pack)
    if raw_pack.is_symlink():
        report.problems.append(
            ChainProblem("error", "pack_symlink", "pack root may not be a symlink")
        )
        return report
    if not raw_pack.is_dir():
        report.problems.append(
            ChainProblem("error", "pack", f"pack is not a directory: {raw_pack}")
        )
        return report

    pack_path = raw_pack.resolve()
    report.pack = pack_path
    for path in pack_path.rglob("*"):
        if path.is_symlink():
            report.problems.append(
                ChainProblem(
                    "error",
                    "pack_symlink",
                    f"canonical pack may not contain symlink: {path.relative_to(pack_path)}",
                )
            )

    changes = pack_path / "changes"
    if changes.is_symlink() or not changes.is_dir():
        report.problems.append(
            ChainProblem(
                "error", "receipt_dir", "pack needs a regular changes/ directory"
            )
        )
        return report

    receipts: dict[str, dict[str, Any]] = {}
    for path in sorted(changes.iterdir()):
        if path.is_symlink() or not path.is_file() or path.suffix != ".md":
            report.problems.append(
                ChainProblem(
                    "error",
                    "receipt_path",
                    f"changes/ may contain only regular <sha256>.md receipts: {path.name}",
                )
            )
            continue
        receipt_id = path.stem
        if not SHA256_RE.fullmatch(receipt_id):
            report.problems.append(
                ChainProblem("error", "receipt_name", f"invalid receipt filename: {path.name}")
            )
            continue
        if _sha256(path) != receipt_id:
            report.problems.append(
                ChainProblem(
                    "error", "receipt_hash", f"receipt bytes do not match filename: {path.name}"
                )
            )
        try:
            frontmatter = parse_frontmatter(path.read_text(encoding="utf-8", errors="strict"))
        except UnicodeError as exc:
            report.problems.append(
                ChainProblem("error", "receipt_parse", f"{path.name}: {exc}")
            )
            continue
        if frontmatter.get("change_version") != 1:
            report.problems.append(
                ChainProblem("error", "receipt_version", f"{path.name}: change_version must be 1")
            )

        previous = frontmatter.get("previous_change")
        if previous is not None and (
            not isinstance(previous, str) or not SHA256_RE.fullmatch(previous)
        ):
            report.problems.append(
                ChainProblem(
                    "error", "receipt_previous", f"{path.name}: invalid previous_change"
                )
            )
            previous = None

        raw_adds = frontmatter.get("adds")
        if not isinstance(raw_adds, list):
            report.problems.append(
                ChainProblem("error", "receipt_adds", f"{path.name}: adds must be a list")
            )
            raw_adds = []
        adds: list[tuple[str, str, str]] = []
        for index, item in enumerate(raw_adds):
            if not isinstance(item, dict):
                report.problems.append(
                    ChainProblem("error", "add", f"{path.name}: adds[{index}] must be a map")
                )
                continue
            relative = _safe_canonical_path(item.get("path"))
            digest = item.get("sha256")
            ref = item.get("ref")
            if relative is None:
                report.problems.append(
                    ChainProblem("error", "add_path", f"{path.name}: unsafe adds[{index}].path")
                )
                continue
            if not isinstance(digest, str) or not SHA256_RE.fullmatch(digest):
                report.problems.append(
                    ChainProblem(
                        "error", "add_sha256", f"{path.name}: invalid adds[{index}].sha256"
                    )
                )
                continue
            if not isinstance(ref, str) or not ref:
                report.problems.append(
                    ChainProblem("error", "add_ref", f"{path.name}: adds[{index}].ref is required")
                )
                continue
            adds.append((relative, digest, ref))
        metadata = {
            key: str(frontmatter.get(key) or "").strip()
            for key in ("actor", "writer_role", "committed_by", "recorded_at", "purpose")
        }
        for key in ("actor", "writer_role", "recorded_at", "purpose"):
            if not metadata[key]:
                report.problems.append(
                    ChainProblem("error", f"receipt_{key}", f"{path.name}: {key} is required")
                )
        receipts[receipt_id] = {
            "previous": previous,
            "adds": adds,
            "metadata": metadata,
        }

    report.receipt_count = len(receipts)
    if not receipts:
        report.problems.append(ChainProblem("error", "receipts", "no valid receipts found"))
        return report

    previous_ids = [spec["previous"] for spec in receipts.values() if spec["previous"]]
    for previous in previous_ids:
        if previous not in receipts:
            report.problems.append(
                ChainProblem("error", "receipt_missing", f"missing previous receipt: {previous}")
            )
    for previous, count in Counter(previous_ids).items():
        if count > 1:
            report.problems.append(
                ChainProblem("error", "receipt_fork", f"receipt has {count} children: {previous}")
            )

    roots = [receipt_id for receipt_id, spec in receipts.items() if spec["previous"] is None]
    tips = sorted(set(receipts) - set(previous_ids))
    if len(roots) != 1:
        report.problems.append(
            ChainProblem(
                "error", "receipt_root", f"expected one genesis receipt, found {len(roots)}"
            )
        )
    if len(tips) != 1:
        report.problems.append(
            ChainProblem("error", "receipt_tip", f"expected one chain tip, found {len(tips)}")
        )

    ordered: list[str] = []
    if len(tips) == 1:
        report.head = tips[0]
        current: str | None = tips[0]
        seen: set[str] = set()
        while current is not None and current in receipts:
            if current in seen:
                report.problems.append(
                    ChainProblem("error", "receipt_cycle", f"receipt cycle includes: {current}")
                )
                break
            seen.add(current)
            ordered.append(current)
            current = receipts[current]["previous"]
        ordered.reverse()
        if len(seen) != len(receipts):
            report.problems.append(
                ChainProblem(
                    "error",
                    "receipt_disconnected",
                    f"chain reaches {len(seen)} of {len(receipts)} receipts",
                )
            )

    if expected_head is None:
        report.problems.append(
            ChainProblem(
                "error",
                "history_recency_unknown",
                "no detached or host-owned expected head was supplied; recency is unproven",
            )
        )
    elif not SHA256_RE.fullmatch(expected_head):
        report.problems.append(
            ChainProblem("error", "expected_head", "expected head must be a lowercase SHA-256")
        )
    elif report.head is not None and expected_head != report.head:
        report.problems.append(
            ChainProblem(
                "error",
                "head_mismatch",
                f"expected {expected_head}, found {report.head}",
            )
        )

    inventory: dict[str, tuple[str, str]] = {}
    ordered_adds: list[tuple[str, str, str, str]] = []
    if len(ordered) == len(receipts):
        report.ordered_receipts = list(ordered)
        for receipt_id in ordered:
            for relative, digest, ref in receipts[receipt_id]["adds"]:
                if relative in inventory:
                    report.problems.append(
                        ChainProblem(
                            "error", "duplicate_path", f"canonical path added twice: {relative}"
                        )
                    )
                    continue
                inventory[relative] = (digest, receipt_id)
                ordered_adds.append((relative, digest, ref, receipt_id))

    report.ordered_adds = ordered_adds
    report.inventory = dict(inventory)
    report.receipt_metadata = {
        receipt_id: dict(spec["metadata"])
        for receipt_id, spec in receipts.items()
    }

    for relative, (digest, receipt_id) in inventory.items():
        path = pack_path / relative
        if not path.is_file() or path.is_symlink():
            report.problems.append(
                ChainProblem(
                    "error", "file_missing", f"{relative} from receipt {receipt_id} is missing"
                )
            )
        elif _sha256(path) != digest:
            report.problems.append(
                ChainProblem("error", "file_hash", f"committed bytes changed: {relative}")
            )

    actual: set[str] = set()
    for path in pack_path.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(pack_path)
        if relative.parts[0] == "changes" or relative.parts[0] in DERIVED_DIRS:
            continue
        actual.add(relative.as_posix())
    for relative in sorted(actual - set(inventory)):
        report.problems.append(
            ChainProblem(
                "error", "unreceipted_file", f"canonical file is not committed: {relative}"
            )
        )

    report.canonical_file_count = len(inventory)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m opff.change_chain", description=__doc__)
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

    report = validate_change_chain(args.pack, expected_head=expected_head)
    for problem in report.problems:
        print(f"{problem.level} {problem.rule}: {problem.detail}")
    print(
        f"head={report.head or 'none'} receipts={report.receipt_count} "
        f"canonical_files={report.canonical_file_count}"
    )
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
