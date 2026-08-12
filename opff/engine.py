"""Run declared OPFF commands through a trusted host registry.

The pack names logical commands in OPFF_AGENT.md. Executable paths and fixed
arguments live in a separate host-owned JSON registry. Version 0.1 runs only
commands classified read_only and never invokes a shell.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .validate import check_secrets, format_report, parse_frontmatter, validate_pack

ENGINE_VERSION = "0.1"
COMMAND_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


class EngineError(ValueError):
    pass


def _inside(path: Path, root: Path) -> bool:
    return path.resolve().is_relative_to(root.resolve())


def reject_pack_symlinks(pack: Path) -> None:
    if not pack.is_dir():
        raise EngineError(f"pack is not a directory: {pack}")
    for path in pack.rglob("*"):
        if path.is_symlink():
            raise EngineError(f"pack may not contain symlinks: {path.relative_to(pack)}")


def validate_protocol(pack: Path) -> None:
    reject_pack_symlinks(pack)
    errors = [
        format_report(report)
        for report in validate_pack(pack, strict=True)
        if report.errors
    ]
    if errors:
        raise EngineError("strict OPFF validation failed:\n" + "\n".join(errors))


def load_manifest(pack: Path) -> set[str]:
    path = pack / "OPFF_AGENT.md"
    if not path.is_file():
        raise EngineError("pack needs OPFF_AGENT.md")
    text = path.read_text(encoding="utf-8", errors="strict")
    if check_secrets(text):
        raise EngineError("OPFF_AGENT.md appears to contain a secret")
    manifest = parse_frontmatter(text)
    if set(manifest) != {"opff_agent_version", "commands"}:
        raise EngineError("OPFF_AGENT.md supports only opff_agent_version and commands")
    if str(manifest.get("opff_agent_version") or "") != ENGINE_VERSION:
        raise EngineError(f"opff_agent_version must be {ENGINE_VERSION!r}")
    raw_commands = manifest.get("commands")
    if not isinstance(raw_commands, list) or not raw_commands:
        raise EngineError("OPFF_AGENT.md commands must be a non-empty list")

    commands: set[str] = set()
    for item in raw_commands:
        if not isinstance(item, dict):
            raise EngineError("each manifest command must be a map")
        command_id = str(item.get("id") or "")
        if not COMMAND_ID_RE.fullmatch(command_id):
            raise EngineError(f"invalid command id {command_id!r}")
        if item.get("access") != "read_only":
            raise EngineError(f"command {command_id!r} must be read_only in engine v0.1")
        if set(item) != {"id", "access"}:
            raise EngineError(
                f"command {command_id!r} may contain only id and access in engine v0.1"
            )
        if command_id in commands:
            raise EngineError(f"duplicate command id {command_id!r}")
        commands.add(command_id)
    return commands


def load_host_command(
    registry_path: Path, pack: Path, command_id: str
) -> tuple[list[str], int]:
    registry_path = registry_path.resolve()
    if _inside(registry_path, pack):
        raise EngineError("host registry must live outside the pack")
    if not registry_path.is_file():
        raise EngineError(f"host registry not found: {registry_path}")
    registry_stat = registry_path.stat()
    if registry_stat.st_uid not in {0, os.getuid()} or registry_stat.st_mode & (
        stat.S_IWGRP | stat.S_IWOTH
    ):
        raise EngineError(
            "host registry must be owned by this user or root and not group/world-writable"
        )

    try:
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EngineError(f"invalid host registry: {exc}") from exc
    if not isinstance(registry, dict) or registry.get("version") != 1:
        raise EngineError("host registry version must be 1")
    commands = registry.get("commands")
    spec = commands.get(command_id) if isinstance(commands, dict) else None
    if not isinstance(spec, dict):
        raise EngineError(f"command {command_id!r} is not installed in the host registry")
    if spec.get("access") != "read_only":
        raise EngineError(f"host command {command_id!r} is not read_only")

    argv = spec.get("argv")
    if not isinstance(argv, list) or not argv or not all(isinstance(x, str) and x for x in argv):
        raise EngineError(f"host command {command_id!r} needs a non-empty string argv")
    executable = Path(argv[0])
    if not executable.is_absolute() or not executable.is_file() or not os.access(executable, os.X_OK):
        raise EngineError(f"host command {command_id!r} needs an executable absolute argv[0]")
    if _inside(executable, pack):
        raise EngineError("host command executable may not live inside the pack")
    for arg in argv[1:]:
        candidate = Path(arg)
        if (candidate.is_absolute() and _inside(candidate, pack)) or (
            not candidate.is_absolute() and (pack / candidate).exists()
        ):
            raise EngineError("host command argv may not reference a file inside the pack")

    timeout = spec.get("timeout_seconds", 30)
    if isinstance(timeout, bool) or not isinstance(timeout, int) or not 1 <= timeout <= 300:
        raise EngineError("timeout_seconds must be an integer from 1 through 300")
    return argv, timeout


def run(pack: Path, registry: Path, command_id: str) -> dict[str, Any]:
    pack = pack.resolve()
    validate_protocol(pack)
    if command_id not in load_manifest(pack):
        raise EngineError(f"command {command_id!r} is not declared by the pack")
    argv, timeout = load_host_command(registry, pack, command_id)

    started = datetime.now(timezone.utc)
    env = {
        "LANG": "C.UTF-8",
        "PATH": os.defpath,
        "OPFF_PACK": str(pack),
    }
    try:
        result = subprocess.run(
            argv,
            cwd=pack,
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        exit_code: int | None = result.returncode
        stdout, stderr = result.stdout, result.stderr
        outcome = "command_passed" if result.returncode == 0 else "command_failed"
    except subprocess.TimeoutExpired as exc:
        exit_code = None
        stdout = exc.stdout or ""
        stderr = exc.stderr or ""
        outcome = "command_timed_out"

    return {
        "receipt_version": 1,
        "engine_version": ENGINE_VERSION,
        "command": command_id,
        "access": "read_only",
        "protocol_validation": "strict_passed",
        "outcome": outcome,
        "exit_code": exit_code,
        "started_at": started.isoformat(),
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "stdout": stdout,
        "stderr": stderr,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="opff-engine", description=__doc__)
    subparsers = parser.add_subparsers(dest="action", required=True)

    validate_parser = subparsers.add_parser("validate", help="validate pack and command manifest")
    validate_parser.add_argument("pack", type=Path)

    run_parser = subparsers.add_parser("run", help="run one declared read-only host command")
    run_parser.add_argument("pack", type=Path)
    run_parser.add_argument("command")
    run_parser.add_argument("--registry", required=True, type=Path)
    args = parser.parse_args(argv)

    try:
        if args.action == "validate":
            validate_protocol(args.pack.resolve())
            commands = load_manifest(args.pack.resolve())
            print(json.dumps({"protocol_validation": "strict_passed", "commands": sorted(commands)}))
            return 0
        receipt = run(args.pack, args.registry, args.command)
        print(json.dumps(receipt, indent=2))
        return 0 if receipt["outcome"] == "command_passed" else 1
    except EngineError as exc:
        print(json.dumps({"outcome": "refused", "error": str(exc)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
