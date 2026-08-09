"""opff.validate — check documents and packs against OPFF v0.1.1.

A format without a checker is a suggestion. Stdlib only (same approach as orf/odfw):
small frontmatter subset parsed without PyYAML.

    python3 -m opff.validate <file-or-pack-dir>...
    python3 -m opff.validate --selftest
    python3 -m opff.validate --strict examples/minimal
"""

from __future__ import annotations

import argparse
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from . import OKF_VERSION, OPFF_VERSION

FACE_TYPE = "household"
CONCEPT_TYPE = "finance-concept"
KINDS = {
    "account",
    "transaction",
    "category",
    "categorization_rule",
    "recurring",
}
ACCOUNT_CLASSES = {"asset", "liability", "equity", "income", "expense"}
TX_STATUS = {"pending", "cleared", "reconciled"}
REVIEW_STATUS = {"unreconciled", "needs_human", "reconciled"}
FACE_STATUS = {"bootstrap", "importing", "reconciling", "operating", "archived"}
RULE_STATUS = {"proposed", "active", "deprecated"}
STREAM_KINDS = {"subscription", "bill", "paycheck", "transfer", "other"}
CAT_METHODS = {"plaid_default", "rule", "human", "agent_suggested"}
TIERS = {"human", "job", "agent"}
PLACEHOLDERS = {"tbd", "todo", "later", "unknown", "none", "n/a", "placeholder"}
BALANCE_CLASSES = {"asset", "liability"}

ID_RE = re.compile(r"^opff:[a-z0-9][a-z0-9._-]*(?::[a-z0-9][a-z0-9._-]*){1,8}$")
EXTERNAL_RE = re.compile(
    r"^(?P<profile>emf|orf|opf|okf):(?P<pack>[a-z0-9][a-z0-9._-]*):"
    r"(?P<object>[a-z0-9][a-z0-9:._/-]*)@(?P<revision>[A-Za-z0-9._-]+)$"
)
IMPORT_RE = re.compile(
    r"^(?P<profile>emf|orf|opf|okf):(?P<pack>[a-z0-9][a-z0-9._-]*)@"
    r"(?P<revision>[A-Za-z0-9._-]+)$"
)
SECRETISH = re.compile(
    r"(?i)(password\s*[:=]\s*\S+|postgres(ql)?://[^:]+:[^@]+@|"
    r"-----BEGIN (RSA |OPENSSH )?PRIVATE KEY-----|"
    r"\b(sk_live_|sk_test_|xox[baprs]-)[A-Za-z0-9_-]+)"
)
AMOUNT_TOL = 1e-9


@dataclass
class Problem:
    level: str  # error | warn
    rule: str
    detail: str


@dataclass
class Report:
    path: Path
    problems: list[Problem] = field(default_factory=list)

    @property
    def errors(self) -> list[Problem]:
        return [p for p in self.problems if p.level == "error"]


def parse_frontmatter(text: str) -> dict[str, Any]:
    """Parse the small YAML subset OPFF uses (maps + dashed lists; no PyYAML)."""
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    return _parse_yaml_block(text[3:end])


def _parse_yaml_block(block: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    stack: list[tuple[int, dict[str, Any] | list[Any]]] = [(-1, out)]
    lines = block.splitlines()
    i = 0
    while i < len(lines):
        raw = lines[i]
        if not raw.strip() or raw.lstrip().startswith("#"):
            i += 1
            continue
        indent = len(raw) - len(raw.lstrip())
        line = raw.strip()
        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()
        container = stack[-1][1]

        if line.startswith("- "):
            item_text = line[2:].strip()
            if isinstance(container, list):
                if item_text.startswith("{") and item_text.endswith("}"):
                    container.append(_parse_flow_map(item_text))
                elif item_text and ":" in item_text:
                    # map list item; keep open for indented sibling keys
                    key, _, val = item_text.partition(":")
                    key, val = key.strip(), val.strip()
                    if val.startswith("{") and val.endswith("}"):
                        child = {key: _parse_flow_map(val)}
                    elif val.startswith("[") and val.endswith("]"):
                        inner = val[1:-1].strip()
                        child = {
                            key: (
                                [x.strip().strip("'\"") for x in _split_flow_list(inner)]
                                if inner
                                else []
                            )
                        }
                    elif val == "":
                        child = {key: {}}
                    else:
                        child = {key: _scalar(val)}
                    container.append(child)
                    # indent of content under this list item is > list dash indent
                    stack.append((indent, child))
                elif item_text == "":
                    child = {}
                    container.append(child)
                    stack.append((indent, child))
                else:
                    container.append(_scalar(item_text))
            i += 1
            continue

        if ":" not in line or not isinstance(container, dict):
            i += 1
            continue
        key, _, val = line.partition(":")
        key, val = key.strip(), val.strip()

        if val == "":
            j = i + 1
            kind = "empty"
            while j < len(lines):
                if not lines[j].strip() or lines[j].lstrip().startswith("#"):
                    j += 1
                    continue
                ind2 = len(lines[j]) - len(lines[j].lstrip())
                if ind2 <= indent:
                    break
                s = lines[j].strip()
                kind = "list" if s.startswith("- ") else "map"
                break
            if kind == "list":
                items: list[Any] = []
                container[key] = items
                stack.append((indent, items))
                i += 1
                continue
            if kind == "map":
                child_map: dict[str, Any] = {}
                container[key] = child_map
                stack.append((indent, child_map))
                i += 1
                continue
            container[key] = {}
            i += 1
            continue

        if val.startswith("[") and val.endswith("]"):
            inner = val[1:-1].strip()
            if not inner:
                container[key] = []
            else:
                container[key] = [x.strip().strip("'\"") for x in _split_flow_list(inner)]
        elif val.startswith("{") and val.endswith("}"):
            container[key] = _parse_flow_map(val)
        else:
            container[key] = _scalar(val)
        i += 1
    return out


def _split_flow_list(inner: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in inner:
        if ch == "{":
            depth += 1
            buf.append(ch)
        elif ch == "}":
            depth -= 1
            buf.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    if buf:
        parts.append("".join(buf).strip())
    return parts


def _parse_flow_map(text: str) -> dict[str, Any]:
    inner = text.strip()
    if inner.startswith("{") and inner.endswith("}"):
        inner = inner[1:-1].strip()
    out: dict[str, Any] = {}
    if not inner:
        return out
    for part in _split_flow_list(inner):
        if ":" not in part:
            continue
        k, _, v = part.partition(":")
        out[k.strip()] = _scalar(v.strip())
    return out


def _scalar(val: str) -> Any:
    val = val.strip().strip("'\"")
    if val.lower() in ("null", "~", "none"):
        return None
    if val.lower() in ("true", "false"):
        return val.lower() == "true"
    try:
        if re.fullmatch(r"-?\d+", val):
            return int(val)
        if re.fullmatch(r"-?\d+\.\d+", val):
            return float(val)
    except ValueError:
        pass
    return val


def as_list(val: Any) -> list[Any]:
    if val is None:
        return []
    if isinstance(val, list):
        return val
    return [val]


def tier_of(by: str) -> str:
    return (by or "").split(":", 1)[0]


def _num(val: Any) -> float | None:
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        try:
            return float(val)
        except ValueError:
            return None
    return None


def check_secrets(text: str) -> list[Problem]:
    if SECRETISH.search(text):
        return [
            Problem(
                "error",
                "secrets",
                "document appears to contain a secret or password URL — use credential-plane locators only",
            )
        ]
    return []


def check_id(opff_id: Any, *, field: str = "opff_id") -> list[Problem]:
    p: list[Problem] = []
    s = str(opff_id or "")
    if not s:
        p.append(Problem("error", field, f"{field} is required"))
    elif not ID_RE.match(s):
        p.append(
            Problem(
                "error",
                f"{field}_shape",
                f"{field}={s!r} — expected opff:<pack>:… lowercase segments",
            )
        )
    return p


def check_verified(v: Any) -> list[Problem]:
    p: list[Problem] = []
    if not v:
        return p
    if not isinstance(v, dict):
        return [Problem("error", "verified", "verified must be a map")]
    by = str(v.get("by") or "")
    if by and tier_of(by) not in TIERS:
        p.append(
            Problem(
                "error",
                "verified.by",
                f"by={by!r} — must start with human:, job: or agent:",
            )
        )
    if not (str(v.get("method") or "").strip()):
        p.append(Problem("warn", "method", "no method — OKF: verified without one is a feeling"))
    sa = v.get("stale_after")
    if sa is not None and str(sa).strip() and parse_iso_date(sa) is None:
        p.append(
            Problem(
                "error",
                "verified.stale_after",
                f"stale_after={sa!r} — expected ISO date YYYY-MM-DD (optional time ignored)",
            )
        )
    return p


def parse_iso_date(val: Any) -> date | None:
    """Parse YYYY-MM-DD or datetime prefix; return date or None."""
    s = str(val or "").strip()
    if not s:
        return None
    # date only or datetime
    head = s[:10]
    try:
        return date.fromisoformat(head)
    except ValueError:
        return None


def utc_today() -> date:
    return datetime.now(timezone.utc).date()


def check_external_list(
    values: Any,
    *,
    field: str,
    allowed_profiles: set[str],
    imports: set[str],
    strict: bool,
) -> list[Problem]:
    p: list[Problem] = []
    for raw in as_list(values):
        if not isinstance(raw, str):
            p.append(Problem("error", field, f"{field} entries must be strings"))
            continue
        m = EXTERNAL_RE.match(raw)
        if not m:
            p.append(
                Problem(
                    "error",
                    f"{field}_shape",
                    f"{raw!r} — expected profile:pack:object@revision",
                )
            )
            continue
        if m.group("profile") not in allowed_profiles:
            p.append(
                Problem(
                    "error",
                    f"{field}_profile",
                    f"{raw!r} — {field} allows only {sorted(allowed_profiles)}",
                )
            )
            continue
        key = f"{m.group('profile')}:{m.group('pack')}@{m.group('revision')}"
        if key not in imports:
            level = "error" if strict else "warn"
            p.append(
                Problem(
                    level,
                    f"{field}_import",
                    f"{raw!r} not covered by face imports ({key})",
                )
            )
    return p


def validate_postings(postings: Any) -> list[Problem]:
    p: list[Problem] = []
    if postings is None:
        return p
    if not isinstance(postings, list) or len(postings) < 2:
        p.append(Problem("error", "postings_count", "postings requires at least two legs"))
        return p
    sums: dict[str, float] = defaultdict(float)
    for i, leg in enumerate(postings):
        if not isinstance(leg, dict):
            p.append(Problem("error", "postings_leg", f"leg {i} must be a map"))
            continue
        acct = leg.get("account")
        if not acct:
            p.append(Problem("error", "postings_account", f"leg {i} needs account"))
        amt = leg.get("amount")
        if isinstance(amt, dict):
            n = _num(amt.get("value"))
            cur = str(amt.get("currency") or "")
        else:
            n = None
            cur = ""
        if n is None or not cur:
            p.append(
                Problem(
                    "error",
                    "postings_amount",
                    f"leg {i} needs amount: {{value, currency}}",
                )
            )
            continue
        sums[cur] += n
    for cur, total in sums.items():
        if abs(total) > AMOUNT_TOL:
            p.append(
                Problem(
                    "error",
                    "postings_balance",
                    f"postings for {cur} sum to {total}, need 0",
                )
            )
    return p


def validate_face(fm: dict[str, Any], *, strict: bool = False) -> list[Problem]:
    p: list[Problem] = []
    if not fm:
        return [Problem("error", "frontmatter", "pack face needs YAML frontmatter")]

    if str(fm.get("okf_version") or "") != OKF_VERSION:
        p.append(
            Problem(
                "error",
                "okf_base",
                f"every OPFF document must be OKF v{OKF_VERSION} "
                f"(okf_version={fm.get('okf_version')!r})",
            )
        )

    if "opff_version" not in fm:
        p.append(Problem("error", "opff_version", "pack face must set opff_version"))
    else:
        ver = str(fm.get("opff_version"))
        if not re.fullmatch(r"\d+\.\d+\.\d+", ver):
            p.append(
                Problem(
                    "error",
                    "opff_version_shape",
                    f"opff_version={ver!r} — expected X.Y.Z",
                )
            )
        elif ver != OPFF_VERSION:
            p.append(
                Problem(
                    "warn",
                    "opff_version",
                    f"document declares {ver}; this validator implements {OPFF_VERSION}",
                )
            )

    if str(fm.get("profile") or "") != "opff":
        p.append(Problem("error", "profile", "pack face profile must be opff"))

    if str(fm.get("type") or "") != FACE_TYPE:
        p.append(Problem("error", "type", f"pack face type must be {FACE_TYPE!r}"))

    p.extend(check_id(fm.get("opff_id")))

    if not str(fm.get("title") or "").strip():
        p.append(Problem("error", "title", "pack face needs a title"))

    status = str(fm.get("status") or "").strip()
    if status not in FACE_STATUS:
        p.append(
            Problem("error", "status", f"status={status!r} not in {sorted(FACE_STATUS)}")
        )

    plane = str(fm.get("plane") or "").strip()
    if plane != "personal":
        p.append(
            Problem(
                "error",
                "plane",
                f"plane={plane!r} — v0.1 only allows personal (work data uses other profiles)",
            )
        )

    p.extend(check_verified(fm.get("verified")))

    imports: set[str] = set()
    for raw in as_list(fm.get("imports")):
        if not isinstance(raw, str):
            p.append(Problem("error", "imports", "imports entries must be strings"))
            continue
        if not IMPORT_RE.match(raw):
            p.append(
                Problem(
                    "error",
                    "imports_shape",
                    f"{raw!r} — expected profile:pack@revision",
                )
            )
        else:
            imports.add(raw)

    p.extend(
        check_external_list(
            fm.get("policy"),
            field="policy",
            allowed_profiles={"emf"},
            imports=imports,
            strict=strict,
        )
    )
    p.extend(
        check_external_list(
            fm.get("research"),
            field="research",
            allowed_profiles={"orf"},
            imports=imports,
            strict=strict,
        )
    )
    p.extend(
        check_external_list(
            fm.get("product"),
            field="product",
            allowed_profiles={"opf"},
            imports=imports,
            strict=strict,
        )
    )

    for ng in as_list(fm.get("non_goals")):
        if isinstance(ng, str) and ng.strip().lower() in PLACEHOLDERS:
            p.append(Problem("error", "non_goals_placeholder", f"non_goals has placeholder {ng!r}"))

    return p


def validate_concept(fm: dict[str, Any], *, strict: bool = False) -> list[Problem]:
    p: list[Problem] = []
    if not fm:
        return [Problem("error", "frontmatter", "concept needs YAML frontmatter")]

    if str(fm.get("okf_version") or "") != OKF_VERSION:
        p.append(
            Problem(
                "error",
                "okf_base",
                f"okf_version={fm.get('okf_version')!r} — need {OKF_VERSION}",
            )
        )
    if "opff_version" not in fm:
        p.append(Problem("error", "opff_version", "concept must set opff_version"))
    else:
        ver = str(fm.get("opff_version"))
        if not re.fullmatch(r"\d+\.\d+\.\d+", ver):
            p.append(Problem("error", "opff_version_shape", "opff_version must be X.Y.Z"))
        elif ver != OPFF_VERSION:
            p.append(
                Problem(
                    "warn",
                    "opff_version",
                    f"document declares {ver}; this validator implements {OPFF_VERSION}",
                )
            )

    if str(fm.get("profile") or "") != "opff":
        p.append(Problem("error", "profile", "profile must be opff"))
    if str(fm.get("type") or "") != CONCEPT_TYPE:
        p.append(Problem("error", "type", f"type must be {CONCEPT_TYPE!r}"))

    p.extend(check_id(fm.get("opff_id")))
    if not str(fm.get("title") or "").strip():
        p.append(Problem("error", "title", "title required"))

    kind = str(fm.get("kind") or "")
    if kind not in KINDS:
        p.append(Problem("error", "kind", f"kind={kind!r} not in {sorted(KINDS)}"))
        return p

    p.extend(check_verified(fm.get("verified")))

    if kind == "account":
        ac = str(fm.get("account_class") or "")
        if ac not in ACCOUNT_CLASSES:
            p.append(
                Problem(
                    "error",
                    "account_class",
                    f"account_class={ac!r} not in {sorted(ACCOUNT_CLASSES)}",
                )
            )
        if not str(fm.get("currency") or "").strip():
            p.append(Problem("error", "currency", "account needs currency"))
        src = fm.get("source")
        if isinstance(src, dict) and "item_id" in src and not str(src.get("item_id") or "").strip():
            p.append(Problem("error", "source.item_id", "source.item_id if present must be non-empty"))

    elif kind == "transaction":
        if not str(fm.get("posted_at") or "").strip():
            p.append(Problem("error", "posted_at", "transaction needs posted_at"))
        amt = fm.get("amount")
        if not isinstance(amt, dict) or _num(amt.get("value")) is None or not amt.get("currency"):
            p.append(
                Problem(
                    "error",
                    "amount",
                    "transaction needs amount: {value, currency}",
                )
            )
        if not str(fm.get("account") or "").strip():
            p.append(Problem("error", "account", "transaction needs account opff_id"))
        st = str(fm.get("status") or "")
        if st not in TX_STATUS:
            p.append(Problem("error", "status", f"status={st!r} not in {sorted(TX_STATUS)}"))
        src = fm.get("source")
        if not isinstance(src, dict):
            p.append(Problem("error", "source", "transaction needs source map"))
        else:
            if not str(src.get("provider") or "").strip():
                p.append(Problem("error", "source.provider", "source.provider required"))
            if not str(src.get("transaction_id") or "").strip():
                p.append(
                    Problem(
                        "error",
                        "source.transaction_id",
                        "source.transaction_id required (immutable import id)",
                    )
                )
            if "item_id" in src and not str(src.get("item_id") or "").strip():
                p.append(
                    Problem(
                        "error",
                        "source.item_id",
                        "source.item_id if present must be non-empty",
                    )
                )
        review = fm.get("review")
        if review is not None:
            if not isinstance(review, dict):
                p.append(Problem("error", "review", "review must be a map"))
            else:
                rs = str(review.get("status") or "").strip()
                if not rs:
                    p.append(
                        Problem(
                            "error",
                            "review.status",
                            f"review.status required when review present — one of {sorted(REVIEW_STATUS)}",
                        )
                    )
                elif rs not in REVIEW_STATUS:
                    p.append(
                        Problem(
                            "error",
                            "review.status",
                            f"review.status={rs!r} not in {sorted(REVIEW_STATUS)}",
                        )
                    )
                rby = str(review.get("by") or "")
                if rby and tier_of(rby) not in TIERS:
                    p.append(
                        Problem(
                            "error",
                            "review.by",
                            f"review.by={rby!r} — must start with human:, job: or agent:",
                        )
                    )
        catz = fm.get("categorization")
        if isinstance(catz, dict):
            method = str(catz.get("method") or "")
            if method and method not in CAT_METHODS:
                p.append(
                    Problem(
                        "error",
                        "categorization.method",
                        f"method={method!r} not in {sorted(CAT_METHODS)}",
                    )
                )
        p.extend(validate_postings(fm.get("postings")))
        if fm.get("postings") is None:
            p.append(
                Problem(
                    "warn",
                    "postings_missing",
                    "transaction has no postings — double-entry not enforced",
                )
            )

    elif kind == "category":
        if not str(fm.get("path") or "").strip():
            p.append(Problem("error", "path", "category needs path (e.g. food.groceries)"))

    elif kind == "categorization_rule":
        st = str(fm.get("status") or "")
        if st not in RULE_STATUS:
            p.append(
                Problem("error", "status", f"status={st!r} not in {sorted(RULE_STATUS)}")
            )
        match = fm.get("match")
        if not isinstance(match, dict) or not match:
            p.append(Problem("error", "match", "rule needs non-empty match map"))
        else:
            keys = set(match.keys())
            useful = {"merchant_pattern", "account", "amount", "min", "max"}
            # amount may be nested
            has_amount = "amount" in match or "min" in match or "max" in match
            if not (
                "merchant_pattern" in keys
                or "account" in keys
                or has_amount
            ):
                p.append(
                    Problem(
                        "error",
                        "match_empty",
                        "match needs merchant_pattern, account, and/or amount bounds",
                    )
                )
        then = fm.get("then")
        if not isinstance(then, dict) or not then.get("category"):
            p.append(Problem("error", "then", "rule needs then.category"))

    elif kind == "recurring":
        sk = str(fm.get("stream_kind") or "")
        if sk not in STREAM_KINDS:
            p.append(
                Problem(
                    "error",
                    "stream_kind",
                    f"stream_kind={sk!r} not in {sorted(STREAM_KINDS)}",
                )
            )
        if not str(fm.get("interval") or "").strip():
            p.append(Problem("error", "interval", "recurring needs interval"))

    _ = strict  # reserved for future concept-level strictness
    return p


def validate_pack(root: Path, *, strict: bool = False) -> list[Report]:
    reports: list[Report] = []
    root = root.resolve()
    if not root.is_dir():
        return [Report(root, [Problem("error", "pack", "not a directory")])]

    face_path = root / "index.md"
    if not face_path.is_file():
        return [
            Report(
                face_path,
                [Problem("error", "face_missing", "pack needs index.md (OPFF face)")],
            )
        ]

    face_text = face_path.read_text(encoding="utf-8", errors="replace")
    face_fm = parse_frontmatter(face_text)
    face_probs = validate_face(face_fm, strict=strict)
    face_probs.extend(check_secrets(face_text))
    reports.append(Report(face_path, face_probs))

    log = root / "log.md"
    if not log.is_file():
        reports.append(
            Report(log, [Problem("warn", "log_missing", "OKF/OPFF packs SHOULD include log.md")])
        )

    kind_dirs = {
        "accounts": "account",
        "transactions": "transaction",
        "categories": "category",
        "rules": "categorization_rule",
        "recurring": "recurring",
    }
    ids: dict[str, Path] = {}
    counts: dict[str, int] = defaultdict(int)

    for dirname, expected_kind in kind_dirs.items():
        d = root / dirname
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.md")):
            text = f.read_text(encoding="utf-8", errors="replace")
            fm = parse_frontmatter(text)
            probs = validate_concept(fm, strict=strict)
            probs.extend(check_secrets(text))
            kind = str(fm.get("kind") or "")
            if kind and kind != expected_kind:
                probs.append(
                    Problem(
                        "error",
                        "kind_dir",
                        f"kind={kind!r} lives under {dirname}/ (expected {expected_kind})",
                    )
                )
            oid = str(fm.get("opff_id") or "")
            if oid:
                if oid in ids:
                    probs.append(
                        Problem(
                            "error",
                            "duplicate_id",
                            f"opff_id {oid!r} already used by {ids[oid]}",
                        )
                    )
                else:
                    ids[oid] = f
                counts[kind] += 1
            reports.append(Report(f, probs))

    # referential checks for transactions
    for f in sorted((root / "transactions").glob("*.md")) if (root / "transactions").is_dir() else []:
        fm = parse_frontmatter(f.read_text(encoding="utf-8", errors="replace"))
        probs: list[Problem] = []
        acct = str(fm.get("account") or "")
        if acct and acct not in ids:
            probs.append(
                Problem(
                    "error" if strict else "warn",
                    "account_ref",
                    f"account {acct!r} not found in pack",
                )
            )
        cat = str(fm.get("category") or "")
        if cat and cat not in ids:
            probs.append(
                Problem(
                    "error" if strict else "warn",
                    "category_ref",
                    f"category {cat!r} not found in pack",
                )
            )
        postings = fm.get("postings")
        if isinstance(postings, list):
            for leg in postings:
                if isinstance(leg, dict):
                    la = str(leg.get("account") or "")
                    if la and la not in ids:
                        probs.append(
                            Problem(
                                "error" if strict else "warn",
                                "posting_account_ref",
                                f"posting account {la!r} not found in pack",
                            )
                        )
        if probs:
            # merge into existing report for this path
            for rep in reports:
                if rep.path.resolve() == f.resolve():
                    rep.problems.extend(probs)
                    break
            else:
                reports.append(Report(f, probs))

    status = str(face_fm.get("status") or "")
    if status == "operating":
        if counts.get("account", 0) < 1:
            reports.append(
                Report(
                    face_path,
                    [
                        Problem(
                            "error" if strict else "warn",
                            "operating_accounts",
                            "status: operating should include ≥1 account",
                        )
                    ],
                )
            )
        if counts.get("transaction", 0) < 1:
            reports.append(
                Report(
                    face_path,
                    [
                        Problem(
                            "error" if strict else "warn",
                            "operating_transactions",
                            "status: operating should include ≥1 transaction",
                        )
                    ],
                )
            )
        # Freshness: asset/liability accounts need stale_after; past dates fail-closed under strict
        today = utc_today()
        accts_dir = root / "accounts"
        if accts_dir.is_dir():
            for f in sorted(accts_dir.glob("*.md")):
                fm = parse_frontmatter(f.read_text(encoding="utf-8", errors="replace"))
                if str(fm.get("kind") or "") != "account":
                    continue
                ac = str(fm.get("account_class") or "")
                if ac not in BALANCE_CLASSES:
                    continue
                probs: list[Problem] = []
                v = fm.get("verified") if isinstance(fm.get("verified"), dict) else {}
                sa_raw = v.get("stale_after") if v else None
                if not sa_raw or not str(sa_raw).strip():
                    probs.append(
                        Problem(
                            "warn",
                            "operating_stale_after_missing",
                            f"operating pack: asset/liability account should set verified.stale_after",
                        )
                    )
                else:
                    sa = parse_iso_date(sa_raw)
                    if sa is not None and sa < today:
                        probs.append(
                            Problem(
                                "warn",
                                "operating_stale",
                                f"verified.stale_after={sa.isoformat()} is before today ({today.isoformat()}) — treat feed as stale",
                            )
                        )
                if probs:
                    for rep in reports:
                        if rep.path.resolve() == f.resolve():
                            rep.problems.extend(probs)
                            break
                    else:
                        reports.append(Report(f, probs))

    if strict:
        for rep in reports:
            for prob in rep.problems:
                if prob.level == "warn":
                    prob.level = "error"

    return reports


def validate_path(path: Path, *, strict: bool = False) -> list[Report]:
    path = path.resolve()
    if path.is_dir():
        if (path / "index.md").is_file():
            return validate_pack(path, strict=strict)
        reports: list[Report] = []
        for f in sorted(path.rglob("*.md")):
            if f.name == "log.md":
                continue
            text = f.read_text(encoding="utf-8", errors="replace")
            fm = parse_frontmatter(text)
            if str(fm.get("type") or "") == FACE_TYPE:
                probs = validate_face(fm, strict=strict)
            else:
                probs = validate_concept(fm, strict=strict)
            probs.extend(check_secrets(text))
            reports.append(Report(f, probs))
        return reports
    if path.is_file():
        text = path.read_text(encoding="utf-8", errors="replace")
        fm = parse_frontmatter(text)
        if path.name == "index.md" or str(fm.get("type") or "") == FACE_TYPE:
            probs = validate_face(fm, strict=strict)
        else:
            probs = validate_concept(fm, strict=strict)
        probs.extend(check_secrets(text))
        return [Report(path, probs)]
    return [Report(path, [Problem("error", "path", "not found")])]


def format_report(rep: Report) -> str:
    errors = rep.errors
    mark = "FAIL" if errors else ("warn" if rep.problems else "ok  ")
    lines = [f"{mark}  {rep.path}"]
    for x in rep.problems:
        lines.append(f"        {x.level:<5} {x.rule}: {x.detail}")
    return "\n".join(lines)


def selftest() -> int:
    # unit: face gates
    def face(**kw: Any) -> dict[str, Any]:
        base: dict[str, Any] = {
            "okf_version": OKF_VERSION,
            "opff_version": OPFF_VERSION,
            "profile": "opff",
            "type": "household",
            "opff_id": "opff:demo:household",
            "title": "Demo",
            "status": "bootstrap",
            "plane": "personal",
            "verified": {"by": "human:daniel", "at": "2026-08-08", "method": "selftest"},
        }
        base.update(kw)
        return base

    def txn(**kw: Any) -> dict[str, Any]:
        base: dict[str, Any] = {
            "okf_version": OKF_VERSION,
            "opff_version": OPFF_VERSION,
            "profile": "opff",
            "type": "finance-concept",
            "kind": "transaction",
            "opff_id": "opff:demo:txn:1",
            "title": "Demo txn",
            "posted_at": "2026-08-07",
            "amount": {"value": -10.0, "currency": "USD"},
            "account": "opff:demo:account:checking",
            "status": "cleared",
            "source": {"provider": "plaid", "transaction_id": "tx_demo_1"},
            "postings": [
                {
                    "account": "opff:demo:account:checking",
                    "amount": {"value": -10.0, "currency": "USD"},
                },
                {
                    "account": "opff:demo:account:expenses",
                    "amount": {"value": 10.0, "currency": "USD"},
                },
            ],
            "verified": {"by": "job:importer", "at": "2026-08-08", "method": "selftest"},
        }
        base.update(kw)
        return base

    errs = lambda d, face_role=False: {
        p.rule
        for p in (validate_face(d) if face_role else validate_concept(d))
        if p.level == "error"
    }

    assert "plane" in errs(face(plane="work"), face_role=True)
    assert "type" in errs(face(type="warehouse"), face_role=True)
    assert not errs(face(), face_role=True)

    assert "source.transaction_id" in errs(
        txn(source={"provider": "plaid"}),
    )
    assert "source.item_id" in errs(
        txn(source={"provider": "plaid", "transaction_id": "tx1", "item_id": ""}),
    )
    assert "review.status" in errs(
        txn(review={"status": "pending"}),
    )
    assert "review.status" not in errs(
        txn(review={"status": "needs_human", "by": "human:daniel"}),
    )
    assert "postings_balance" in errs(
        txn(
            postings=[
                {"account": "a", "amount": {"value": -10, "currency": "USD"}},
                {"account": "b", "amount": {"value": 5, "currency": "USD"}},
            ]
        )
    )
    assert "postings_balance" not in errs(txn())

    # frontmatter parse with nested postings
    doc = parse_frontmatter(
        f"""---
okf_version: "{OKF_VERSION}"
opff_version: "{OPFF_VERSION}"
profile: opff
type: finance-concept
kind: transaction
opff_id: opff:demo:txn:parse
title: "Parse me"
posted_at: 2026-08-07
amount: {{value: -1.5, currency: USD}}
account: opff:demo:account:checking
status: cleared
source:
  provider: plaid
  transaction_id: tx_parse
postings:
  - account: opff:demo:account:checking
    amount: {{value: -1.5, currency: USD}}
  - account: opff:demo:account:expenses
    amount: {{value: 1.5, currency: USD}}
verified:
  by: human:daniel
  at: 2026-08-08
  method: parse
---

body
"""
    )
    assert doc["kind"] == "transaction", doc
    assert doc["source"]["transaction_id"] == "tx_parse", doc
    assert isinstance(doc.get("postings"), list) and len(doc["postings"]) == 2, doc
    assert not errs(doc), errs(doc)

    # example pack if present
    example = Path(__file__).resolve().parents[1] / "examples" / "minimal"
    if example.is_dir():
        reports = validate_path(example, strict=True)
        bad = [e for r in reports for e in r.errors]
        if bad:
            for r in reports:
                print(format_report(r))
            print("SELFTEST FAIL: examples/minimal should pass --strict")
            return 1

    print(
        "selftest OK — plane, source id/item_id, review.status, postings, "
        "frontmatter parse, example pack"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="opff.validate", description=__doc__)
    ap.add_argument("paths", nargs="*", type=Path)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument(
        "--strict",
        action="store_true",
        help="treat warnings as errors",
    )
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest()
    if not args.paths:
        ap.error("give a file or pack directory (or --selftest)")

    bad = 0
    n_docs = 0
    for path in args.paths:
        for rep in validate_path(path, strict=args.strict):
            n_docs += 1
            print(format_report(rep))
            if rep.errors:
                bad += 1
    print(f"\n{n_docs} path(s), {bad} with errors")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
