"""Single-writer commit transaction for an OPFF vNext pack.

This is a local, single-host proof. It serializes canonical additions, validates
the prospective pack, writes the receipt last, and advances a host-owned anchor.
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import shutil
import tempfile
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .change_chain import SHA256_RE, _safe_canonical_path
from .revision import ACTOR_RE, CORE_CONTRACT, validate_revision_pack
from .validate import as_list, parse_frontmatter


WRITER_ROLES = {"human", "import", "judgment"}


@dataclass(frozen=True)
class CommitProblem:
    rule: str
    detail: str


@dataclass
class CommitResult:
    status: str
    old_head: str | None = None
    new_head: str | None = None
    receipt: str | None = None
    recovered_previous: bool = False
    problems: list[CommitProblem] = field(default_factory=list)

    @property
    def committed(self) -> bool:
        return self.status == "committed" and not self.problems


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _fsync_dir(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _write_exclusive(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(path, flags, 0o600)
    try:
        with os.fdopen(descriptor, "wb", closefd=False) as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    finally:
        os.close(descriptor)
    _fsync_dir(path.parent)


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb", closefd=False) as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.close(descriptor)
        descriptor = -1
        os.replace(temporary, path)
        _fsync_dir(path.parent)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        if os.path.exists(temporary):
            os.unlink(temporary)


def _host_paths(pack: Path) -> tuple[Path, Path]:
    return (
        pack.parent / f".{pack.name}.opff.lock",
        pack.parent / f".{pack.name}.opff-commit.json",
    )


def _read_anchor(anchor: Path) -> str:
    if anchor.is_symlink() or not anchor.is_file():
        raise ValueError("anchor must be a regular host-owned file")
    value = anchor.read_text(encoding="ascii", errors="strict").strip()
    if not SHA256_RE.fullmatch(value):
        raise ValueError("anchor must contain one lowercase SHA-256")
    return value


def _validate_anchor_location(pack: Path, anchor: Path) -> None:
    resolved_pack = pack.resolve()
    resolved_anchor = anchor.resolve()
    if resolved_anchor == resolved_pack or resolved_pack in resolved_anchor.parents:
        raise ValueError("host anchor must live outside the canonical pack")


def _receipt_bytes(
    *,
    previous: str,
    actor: str,
    writer_role: str,
    committed_by: str,
    purpose: str,
    records: list[dict[str, str]],
) -> bytes:
    timestamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    adds: list[str] = []
    for record in records:
        adds.extend(
            [
                f"  - path: {record['path']}",
                f"    sha256: {record['sha256']}",
                f"    ref: {record['ref']}",
            ]
        )
    body = f'''---
change_version: 1
previous_change: {previous}
actor: {actor}
writer_role: {writer_role}
committed_by: {committed_by}
recorded_at: {timestamp}
purpose: {json.dumps(purpose, ensure_ascii=True)}
adds:
{chr(10).join(adds)}
checks:
  prospective_revision: passed
---

# Canonical OPFF change
'''
    return body.encode("utf-8")


def _load_request(request: dict[str, Any]) -> tuple[dict[str, Any] | None, list[CommitProblem]]:
    problems: list[CommitProblem] = []
    expected_head = request.get("expected_head")
    actor = request.get("actor")
    writer_role = request.get("writer_role")
    purpose = request.get("purpose")
    raw_records = request.get("records")
    if not isinstance(expected_head, str) or not SHA256_RE.fullmatch(expected_head):
        problems.append(CommitProblem("expected_head", "expected_head must be a lowercase SHA-256"))
    if not isinstance(actor, str) or not ACTOR_RE.fullmatch(actor):
        problems.append(CommitProblem("actor", "actor must be a human:, job:, or agent: id"))
    if writer_role not in WRITER_ROLES:
        problems.append(CommitProblem("writer_role", f"writer_role must be one of {sorted(WRITER_ROLES)}"))
    if not isinstance(purpose, str) or not purpose.strip():
        problems.append(CommitProblem("purpose", "purpose is required"))
    if not isinstance(raw_records, list) or not raw_records:
        problems.append(CommitProblem("records", "records must be a non-empty list"))
        raw_records = []

    records: list[dict[str, str]] = []
    seen_paths: set[str] = set()
    for index, raw in enumerate(raw_records):
        if not isinstance(raw, dict):
            problems.append(CommitProblem("record", f"records[{index}] must be an object"))
            continue
        path = _safe_canonical_path(raw.get("path"))
        content = raw.get("content")
        if path is None:
            problems.append(CommitProblem("record_path", f"records[{index}] has an unsafe path"))
            continue
        if path in seen_paths:
            problems.append(CommitProblem("record_path", f"duplicate proposed path {path}"))
            continue
        seen_paths.add(path)
        if not isinstance(content, str) or not content.startswith("---"):
            problems.append(CommitProblem("record_content", f"records[{index}] needs Markdown frontmatter"))
            continue
        fm = parse_frontmatter(content)
        opff_id = fm.get("opff_id")
        revision = fm.get("revision")
        if not isinstance(opff_id, str) or not isinstance(revision, str):
            problems.append(CommitProblem("record_ref", f"records[{index}] needs opff_id and revision"))
            continue
        data = content.encode("utf-8")
        records.append(
            {
                "path": path,
                "content": content,
                "sha256": _sha256_bytes(data),
                "ref": f"{opff_id}@{revision}",
            }
        )
    if problems:
        return None, problems
    return {
        "expected_head": expected_head,
        "actor": actor,
        "writer_role": writer_role,
        "purpose": purpose.strip(),
        "records": records,
    }, []


def _cleanup_journal(journal_path: Path, stage_root: Path | None) -> None:
    if stage_root is not None:
        resolved = stage_root.resolve()
        if resolved.parent == journal_path.parent.resolve() and resolved.name.startswith(".opff-stage-"):
            shutil.rmtree(resolved, ignore_errors=True)
    if journal_path.exists():
        journal_path.unlink()
        _fsync_dir(journal_path.parent)


def _recover_locked(pack: Path, anchor: Path, journal_path: Path) -> tuple[bool, list[CommitProblem]]:
    if not journal_path.exists():
        return False, []
    try:
        journal = json.loads(journal_path.read_text(encoding="utf-8", errors="strict"))
        old_head = str(journal["old_head"])
        new_head = str(journal["new_head"])
        receipt_name = str(journal["receipt"])
        records = journal["records"]
        stage_root = Path(str(journal["stage_root"]))
        anchor_head = _read_anchor(anchor)
    except (OSError, UnicodeError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        return False, [CommitProblem("recovery_journal", f"cannot trust recovery journal: {exc}")]

    if not SHA256_RE.fullmatch(old_head) or not SHA256_RE.fullmatch(new_head):
        return False, [CommitProblem("recovery_journal", "journal heads are invalid")]
    receipt_path = pack / "changes" / receipt_name
    if receipt_name != f"{new_head}.md":
        return False, [CommitProblem("recovery_journal", "journal receipt does not match new head")]

    if receipt_path.is_file():
        if anchor_head not in {old_head, new_head}:
            return False, [CommitProblem("recovery_anchor", "anchor matches neither side of interrupted commit")]
        report = validate_revision_pack(pack, expected_head=new_head)
        if report.errors:
            return False, [
                CommitProblem("recovery_validation", "committed receipt exists but the new pack is invalid")
            ]
        if anchor_head == old_head:
            _atomic_write(anchor, f"{new_head}\n".encode("ascii"))
        _cleanup_journal(journal_path, stage_root)
        return True, []

    if anchor_head != old_head:
        return False, [CommitProblem("recovery_anchor", "receipt is absent but anchor moved")]
    if not isinstance(records, list):
        return False, [CommitProblem("recovery_journal", "journal records are invalid")]

    present: list[tuple[Path, str]] = []
    for item in records:
        if not isinstance(item, dict):
            return False, [CommitProblem("recovery_journal", "journal record entry is invalid")]
        relative = _safe_canonical_path(item.get("path"))
        digest = item.get("sha256")
        if relative is None or not isinstance(digest, str) or not SHA256_RE.fullmatch(digest):
            return False, [CommitProblem("recovery_journal", "journal record path or hash is invalid")]
        target = pack / relative
        if target.exists():
            if target.is_symlink() or not target.is_file() or _sha256_file(target) != digest:
                return False, [
                    CommitProblem("recovery_collision", f"uncommitted path does not match journal: {relative}")
                ]
            present.append((target, relative))

    if present:
        quarantine = pack.parent / f".{pack.name}.opff-recovery" / uuid.uuid4().hex
        for target, relative in present:
            destination = quarantine / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            os.replace(target, destination)
        _fsync_dir(quarantine)

    report = validate_revision_pack(pack, expected_head=old_head)
    if report.errors:
        return False, [CommitProblem("recovery_validation", "pack did not return to the anchored head")]
    _cleanup_journal(journal_path, stage_root)
    return True, []


def recover_interrupted_commit(pack: str | Path, anchor_file: str | Path) -> CommitResult:
    raw_pack = Path(pack).expanduser()
    anchor = Path(anchor_file).expanduser().absolute()
    if raw_pack.is_symlink():
        return CommitResult("blocked", problems=[CommitProblem("pack_symlink", "pack may not be a symlink")])
    pack_path = raw_pack.resolve()
    try:
        _validate_anchor_location(pack_path, anchor)
    except ValueError as exc:
        return CommitResult("blocked", problems=[CommitProblem("anchor", str(exc))])
    lock_path, journal_path = _host_paths(pack_path)
    if lock_path.is_symlink() or journal_path.is_symlink():
        return CommitResult(
            "blocked", problems=[CommitProblem("host_path_symlink", "lock and journal may not be symlinks")]
        )
    lock_path.touch(mode=0o600, exist_ok=True)
    with lock_path.open("r+b") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        recovered, problems = _recover_locked(pack_path, anchor, journal_path)
        return CommitResult("recovered" if recovered else "clean", recovered_previous=recovered, problems=problems)


def commit_change(
    pack: str | Path,
    anchor_file: str | Path,
    request: dict[str, Any],
) -> CommitResult:
    parsed, request_problems = _load_request(request)
    if parsed is None:
        return CommitResult("rejected", problems=request_problems)

    raw_pack = Path(pack).expanduser()
    anchor = Path(anchor_file).expanduser().absolute()
    if raw_pack.is_symlink():
        return CommitResult("rejected", problems=[CommitProblem("pack_symlink", "pack may not be a symlink")])
    pack_path = raw_pack.resolve()
    try:
        _validate_anchor_location(pack_path, anchor)
    except ValueError as exc:
        return CommitResult("rejected", problems=[CommitProblem("anchor", str(exc))])

    lock_path, journal_path = _host_paths(pack_path)
    if lock_path.is_symlink() or journal_path.is_symlink():
        return CommitResult(
            "rejected", problems=[CommitProblem("host_path_symlink", "lock and journal may not be symlinks")]
        )
    lock_path.touch(mode=0o600, exist_ok=True)
    with lock_path.open("r+b") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        recovered, recovery_problems = _recover_locked(pack_path, anchor, journal_path)
        if recovery_problems:
            return CommitResult("blocked", recovered_previous=recovered, problems=recovery_problems)

        try:
            anchor_head = _read_anchor(anchor)
        except (OSError, UnicodeError, ValueError) as exc:
            return CommitResult("rejected", problems=[CommitProblem("anchor", str(exc))])
        if parsed["expected_head"] != anchor_head:
            return CommitResult(
                "conflict",
                old_head=anchor_head,
                recovered_previous=recovered,
                problems=[CommitProblem("stale_head", "request expected_head does not match host anchor")],
            )

        current = validate_revision_pack(pack_path, expected_head=anchor_head)
        if current.errors:
            return CommitResult(
                "blocked",
                old_head=anchor_head,
                recovered_previous=recovered,
                problems=[CommitProblem("current_pack", "current anchored pack is invalid")],
            )
        faces = [record for record in current.records if record.kind == "household"]
        if not faces or CORE_CONTRACT not in as_list(faces[-1].frontmatter.get("contracts")):
            return CommitResult(
                "rejected",
                old_head=anchor_head,
                problems=[CommitProblem("contract", f"pack must declare {CORE_CONTRACT}")],
            )
        canonical_writer = str(faces[-1].frontmatter.get("canonical_writer") or "")

        for record in parsed["records"]:
            if (pack_path / record["path"]).exists():
                return CommitResult(
                    "conflict",
                    old_head=anchor_head,
                    problems=[CommitProblem("path_exists", f"canonical path already exists: {record['path']}")],
                )

        # ponytail: copying is O(pack size); replace with an inventory overlay only
        # after private packs show this is a material commit bottleneck.
        stage_root = Path(tempfile.mkdtemp(prefix=".opff-stage-", dir=pack_path.parent))
        os.chmod(stage_root, 0o700)
        stage_pack = stage_root / "pack"
        journal_written = False
        try:
            shutil.copytree(pack_path, stage_pack, symlinks=True)
            for record in parsed["records"]:
                target = stage_pack / record["path"]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(record["content"], encoding="utf-8")

            receipt_data = _receipt_bytes(
                previous=anchor_head,
                actor=parsed["actor"],
                writer_role=parsed["writer_role"],
                committed_by=canonical_writer,
                purpose=parsed["purpose"],
                records=parsed["records"],
            )
            new_head = _sha256_bytes(receipt_data)
            receipt_name = f"{new_head}.md"
            (stage_pack / "changes" / receipt_name).write_bytes(receipt_data)

            prospective = validate_revision_pack(stage_pack, expected_head=new_head)
            if prospective.errors:
                shutil.rmtree(stage_root, ignore_errors=True)
                return CommitResult(
                    "rejected",
                    old_head=anchor_head,
                    new_head=new_head,
                    recovered_previous=recovered,
                    problems=[
                        CommitProblem(problem.rule, problem.detail)
                        for problem in prospective.errors
                    ],
                )

            # Recheck under the same lock before creating durable intent.
            latest = validate_revision_pack(pack_path, expected_head=anchor_head)
            if latest.errors or _read_anchor(anchor) != anchor_head:
                shutil.rmtree(stage_root, ignore_errors=True)
                return CommitResult(
                    "conflict",
                    old_head=anchor_head,
                    problems=[CommitProblem("head_changed", "pack or anchor changed during validation")],
                )

            journal = {
                "journal_version": 1,
                "old_head": anchor_head,
                "new_head": new_head,
                "receipt": receipt_name,
                "records": [
                    {"path": record["path"], "sha256": record["sha256"]}
                    for record in parsed["records"]
                ],
                "stage_root": str(stage_root),
            }
            _write_exclusive(
                journal_path,
                json.dumps(journal, sort_keys=True, separators=(",", ":")).encode("utf-8"),
            )
            journal_written = True

            for record in parsed["records"]:
                _write_exclusive(pack_path / record["path"], record["content"].encode("utf-8"))
            _write_exclusive(pack_path / "changes" / receipt_name, receipt_data)

            committed = validate_revision_pack(pack_path, expected_head=new_head)
            if committed.errors:
                return CommitResult(
                    "blocked",
                    old_head=anchor_head,
                    new_head=new_head,
                    receipt=receipt_name,
                    problems=[CommitProblem("committed_pack", "newly committed pack failed validation")],
                )
            _atomic_write(anchor, f"{new_head}\n".encode("ascii"))
            _cleanup_journal(journal_path, stage_root)
            return CommitResult(
                "committed",
                old_head=anchor_head,
                new_head=new_head,
                receipt=receipt_name,
                recovered_previous=recovered,
            )
        except (OSError, UnicodeError, ValueError) as exc:
            if not journal_written:
                shutil.rmtree(stage_root, ignore_errors=True)
            return CommitResult(
                "interrupted" if journal_written else "rejected",
                old_head=anchor_head,
                recovered_previous=recovered,
                problems=[CommitProblem("commit_io", str(exc))],
            )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m opff.commit", description=__doc__)
    parser.add_argument("pack", type=Path)
    parser.add_argument("--anchor", type=Path, required=True)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--recover-only", action="store_true")
    args = parser.parse_args(argv)

    if args.recover_only:
        result = recover_interrupted_commit(args.pack, args.anchor)
    else:
        try:
            request = json.loads(args.request.read_text(encoding="utf-8", errors="strict"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            print(f"error request: {exc}")
            return 2
        if not isinstance(request, dict):
            print("error request: root must be an object")
            return 2
        result = commit_change(args.pack, args.anchor, request)

    for problem in result.problems:
        print(f"error {problem.rule}: {problem.detail}")
    print(
        f"status={result.status} old_head={result.old_head or 'none'} "
        f"new_head={result.new_head or 'none'} receipt={result.receipt or 'none'}"
    )
    return 0 if result.status in {"committed", "clean", "recovered"} and not result.problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
