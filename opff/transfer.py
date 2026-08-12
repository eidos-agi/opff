"""Validate an OPFF vNext detached transfer envelope.

The stdlib proof validates transfer claims and canonical signing bytes. It does
not pretend to verify Ed25519; host verification remains a blocking error.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .change_chain import ChangeChainReport, validate_change_chain
from .revision import CORE_CONTRACT
from .validate import check_secrets, parse_frontmatter


@dataclass(frozen=True)
class TransferProblem:
    level: str
    rule: str
    detail: str


@dataclass
class TransferReport:
    pack: Path
    envelope: Path
    chain: ChangeChainReport | None = None
    payload_sha256: str | None = None
    problems: list[TransferProblem] = field(default_factory=list)

    @property
    def errors(self) -> list[TransferProblem]:
        return [problem for problem in self.problems if problem.level == "error"]

    @property
    def ready_for_writes(self) -> bool:
        # Signature verification is intentionally unavailable in this module.
        return False


def canonical_signing_payload(envelope: dict[str, Any]) -> bytes:
    claims = {key: value for key, value in envelope.items() if key != "signature"}
    return json.dumps(
        claims,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or "T" not in value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def build_transfer_manifest(chain: ChangeChainReport) -> dict[str, int | str]:
    entries = [
        (path, digest)
        for path, (digest, _receipt_id) in chain.inventory.items()
    ]
    entries.extend(
        (f"changes/{receipt_id}.md", receipt_id)
        for receipt_id in chain.ordered_receipts
    )
    lines = "".join(f"{digest}  {path}\n" for path, digest in sorted(entries))
    total_bytes = sum((chain.pack / path).stat().st_size for path, _digest in entries)
    return {
        "file_count": len(entries),
        "total_bytes": total_bytes,
        "inventory_sha256": hashlib.sha256(lines.encode("ascii")).hexdigest(),
    }


def validate_transfer_envelope(
    pack: str | Path, envelope_path: str | Path
) -> TransferReport:
    pack_path = Path(pack).expanduser()
    envelope_file = Path(envelope_path).expanduser()
    report = TransferReport(pack=pack_path, envelope=envelope_file)

    if envelope_file.is_symlink() or not envelope_file.is_file():
        report.problems.append(
            TransferProblem("error", "envelope", "envelope must be a regular JSON file")
        )
        return report
    try:
        raw = envelope_file.read_text(encoding="utf-8", errors="strict")
        envelope = json.loads(raw)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        report.problems.append(TransferProblem("error", "envelope_parse", str(exc)))
        return report
    if not isinstance(envelope, dict):
        report.problems.append(
            TransferProblem("error", "envelope_shape", "envelope root must be an object")
        )
        return report
    for problem in check_secrets(raw):
        report.problems.append(TransferProblem("error", problem.rule, problem.detail))

    if envelope.get("transfer_version") != 1:
        report.problems.append(
            TransferProblem("error", "transfer_version", "transfer_version must be 1")
        )
    pack_id = envelope.get("pack_id")
    if not isinstance(pack_id, str) or not pack_id:
        report.problems.append(TransferProblem("error", "pack_id", "pack_id is required"))

    expected_head = envelope.get("expected_head")
    head = expected_head if isinstance(expected_head, str) else None
    chain = validate_change_chain(pack_path, expected_head=head)
    report.chain = chain
    report.pack = chain.pack
    for problem in chain.errors:
        report.problems.append(
            TransferProblem(problem.level, f"chain_{problem.rule}", problem.detail)
        )

    created = _parse_timestamp(envelope.get("created_at"))
    expires = _parse_timestamp(envelope.get("expires_at"))
    if created is None:
        report.problems.append(
            TransferProblem("error", "created_at", "created_at must be a timezone-aware timestamp")
        )
    if expires is None:
        report.problems.append(
            TransferProblem("error", "expires_at", "expires_at must be a timezone-aware timestamp")
        )
    if created and expires and expires <= created:
        report.problems.append(
            TransferProblem("error", "expires_at", "expires_at must be after created_at")
        )
    if expires and expires <= datetime.now(timezone.utc):
        report.problems.append(
            TransferProblem("error", "envelope_expired", "transfer envelope has expired")
        )

    if not chain.errors:
        index_path = chain.pack / "index.md"
        try:
            face = parse_frontmatter(index_path.read_text(encoding="utf-8", errors="strict"))
        except (OSError, UnicodeError) as exc:
            report.problems.append(TransferProblem("error", "pack_face", str(exc)))
            face = {}
        if pack_id != face.get("opff_id"):
            report.problems.append(
                TransferProblem("error", "pack_id", "pack_id does not match the household face")
            )
        required = envelope.get("required_contracts")
        if not isinstance(required, list) or not required or not all(
            isinstance(value, str) and value for value in required
        ):
            report.problems.append(
                TransferProblem(
                    "error",
                    "required_contracts",
                    "required_contracts must be a non-empty list of strings",
                )
            )
        else:
            declared = face.get("contracts")
            declared_contracts = set(declared if isinstance(declared, list) else [])
            missing = set(required) - declared_contracts
            if missing:
                report.problems.append(
                    TransferProblem(
                        "error",
                        "required_contracts",
                        f"pack does not declare required contracts {sorted(missing)}",
                    )
                )
            if CORE_CONTRACT not in required:
                report.problems.append(
                    TransferProblem(
                        "error",
                        "required_contracts",
                        f"first transfer proof requires {CORE_CONTRACT}",
                    )
                )

        claimed_manifest = envelope.get("manifest")
        actual_manifest = build_transfer_manifest(chain)
        if not isinstance(claimed_manifest, dict):
            report.problems.append(
                TransferProblem("error", "manifest", "manifest must be an object")
            )
        else:
            for key, actual in actual_manifest.items():
                if claimed_manifest.get(key) != actual:
                    report.problems.append(
                        TransferProblem(
                            "error",
                            f"manifest.{key}",
                            f"manifest {key} does not match pack ({actual!r})",
                        )
                    )

    signature = envelope.get("signature")
    if not isinstance(signature, dict):
        report.problems.append(
            TransferProblem("error", "signature", "signature must be an object")
        )
    else:
        if signature.get("algorithm") != "ed25519":
            report.problems.append(
                TransferProblem("error", "signature.algorithm", "signature algorithm must be ed25519")
            )
        if not isinstance(signature.get("key_id"), str) or not signature.get("key_id"):
            report.problems.append(
                TransferProblem("error", "signature.key_id", "signature key_id is required")
            )
        value = signature.get("value")
        try:
            decoded = base64.b64decode(value, validate=True) if isinstance(value, str) else b""
        except (binascii.Error, ValueError):
            decoded = b""
        if len(decoded) != 64:
            report.problems.append(
                TransferProblem(
                    "error", "signature.value", "Ed25519 signature must be 64 base64-encoded bytes"
                )
            )

    payload = canonical_signing_payload(envelope)
    report.payload_sha256 = hashlib.sha256(payload).hexdigest()
    report.problems.append(
        TransferProblem(
            "error",
            "signature_unverified",
            "stdlib validation cannot verify Ed25519; host key verification is required before writes",
        )
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m opff.transfer", description=__doc__)
    parser.add_argument("pack", type=Path)
    parser.add_argument("envelope", type=Path)
    args = parser.parse_args(argv)
    report = validate_transfer_envelope(args.pack, args.envelope)
    for problem in report.problems:
        print(f"{problem.level} {problem.rule}: {problem.detail}")
    print(f"payload_sha256={report.payload_sha256 or 'none'} ready_for_writes=false")
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
