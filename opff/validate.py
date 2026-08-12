"""opff.validate — check documents and packs against OPFF v0.1.1.

A format without a checker is a suggestion. Stdlib only (same approach as orf/odfw):
small frontmatter subset parsed without PyYAML.

    python3 -m opff.validate <file-or-pack-dir>...
    python3 -m opff.validate --selftest
    python3 -m opff.validate --strict examples/minimal
"""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

try:
    from _hashlib import openssl_sha256 as sha256
except ImportError:  # pragma: no cover - non-CPython fallback
    from hashlib import sha256

from . import OKF_VERSION, OPFF_VERSION, SUPPORTED_OPFF_VERSIONS

FACE_TYPE = "household"
CONCEPT_TYPE = "finance-concept"
KINDS = {
    "account",
    "transaction",
    "category",
    "categorization_rule",
    "recurring",
    "legal_entity",
    "vendor",
    "vendor_account",
    "product",
    "agreement",
    "invoice",
    "entitlement",
    "decision",
    "outcome",
    "todo",
    "interview",
    "interview_turn",
    "external_record",
}
ACCOUNT_CLASSES = {"asset", "liability", "equity", "income", "expense"}
TX_STATUS = {"pending", "cleared", "reconciled"}
REVIEW_STATUS = {"unreconciled", "needs_human", "reconciled"}
FACE_STATUS = {"bootstrap", "importing", "reconciling", "operating", "archived"}
RULE_STATUS = {"proposed", "active", "deprecated"}
STREAM_KINDS = {"subscription", "bill", "paycheck", "transfer", "other"}
LEGAL_FORMS = {
    "natural_person",
    "llc",
    "corporation",
    "partnership",
    "trust",
    "nonprofit",
    "other",
}
LEGAL_ENTITY_STATUS = {"proposed", "active", "inactive", "dissolved"}
VENDOR_STATUS = {"observed", "active", "inactive", "merged"}
VENDOR_ACCOUNT_STATUS = {"observed", "active", "closed"}
PRODUCT_STATUS = {"observed", "active", "inactive", "discontinued"}
BILLING_MODELS = {"recurring", "usage", "one_time", "hybrid", "other"}
AGREEMENT_KINDS = {
    "subscription",
    "membership",
    "lease",
    "service",
    "insurance",
    "loan",
    "employment",
    "other",
}
AGREEMENT_STATUS = {"observed", "active", "paused", "ended", "disputed"}
INVOICE_STATUS = {"observed", "issued", "paid", "void", "refunded", "disputed"}
ENTITLEMENT_STATUS = {"observed", "active", "suspended", "ended"}
ATTRIBUTION_STATUS = {"suggested", "confirmed", "disputed"}
ATTRIBUTION_METHODS = {"import", "invoice_match", "rule", "human", "agent_suggested"}
DECISION_ACTIONS = {
    "review",
    "cancel",
    "renegotiate",
    "consolidate",
    "switch",
    "dispute",
    "other",
}
DECISION_STATUS = {"proposed", "approved", "rejected", "executed", "superseded"}
OUTCOME_STATUS = {"pending", "observed", "confirmed", "failed"}
TODO_STATUS = {"open", "blocked", "done", "cancelled", "superseded"}
TODO_PRIORITY = {"high", "medium", "low"}
INTERVIEW_STATUS = {"open", "paused", "completed", "abandoned"}
CONSENT_STATUS = {"pending", "granted", "withdrawn"}
REUSE_POLICY = {"durable", "durable_restricted"}
INTERVIEW_TURN_KINDS = {"question", "answer"}
SENSITIVITY = {"personal", "restricted", "credential_pointer_only"}
EXTERNAL_SYSTEM_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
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


def markdown_body(text: str) -> str:
    """Return bytes-to-hash content after the closing frontmatter delimiter."""
    end = text.find("\n---", 3)
    return "" if end == -1 else text[end + 4 :].lstrip("\r\n")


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
                elif item_text and re.match(r"^[^:]+:(?:\s|$)", item_text):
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
    val = val.strip()
    if len(val) >= 2 and val[0] == val[-1] == '"':
        try:
            return json.loads(val)
        except json.JSONDecodeError:
            return val[1:-1]
    if len(val) >= 2 and val[0] == val[-1] == "'":
        return val[1:-1].replace("''", "'")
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


def check_money(
    value: Any, field_name: str, *, currency: str | None = None, nonnegative: bool = False
) -> list[Problem]:
    if not isinstance(value, dict):
        return [Problem("error", field_name, f"{field_name} needs {{value, currency}}")]
    amount = _num(value.get("value"))
    actual_currency = str(value.get("currency") or "")
    if amount is None or not actual_currency:
        return [Problem("error", field_name, f"{field_name} needs {{value, currency}}")]
    problems: list[Problem] = []
    if currency and actual_currency != currency:
        problems.append(
            Problem("error", f"{field_name}.currency", f"{field_name} currency must be {currency}")
        )
    if nonnegative and amount < 0:
        problems.append(Problem("error", field_name, f"{field_name} must be non-negative"))
    return problems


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


def check_opff_version(value: Any, *, context: str) -> list[Problem]:
    if value is None:
        return [Problem("error", "opff_version", f"{context} must set opff_version")]
    version = str(value)
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        return [Problem("error", "opff_version_shape", "opff_version must be X.Y.Z")]
    if version not in SUPPORTED_OPFF_VERSIONS:
        return [
            Problem(
                "warn",
                "opff_version",
                f"document declares {version}; this validator supports "
                f"{sorted(SUPPORTED_OPFF_VERSIONS)}",
            )
        ]
    return []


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

    p.extend(check_opff_version(fm.get("opff_version"), context="pack face"))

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


def validate_concept(
    fm: dict[str, Any], *, strict: bool = False, text: str | None = None
) -> list[Problem]:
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
    p.extend(check_opff_version(fm.get("opff_version"), context="concept"))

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

    if kind in {
        "legal_entity",
        "vendor",
        "vendor_account",
        "product",
        "agreement",
        "invoice",
        "entitlement",
        "decision",
        "outcome",
        "todo",
        "interview",
        "interview_turn",
        "external_record",
    } and str(
        fm.get("opff_version")
    ) != "0.2.0":
        p.append(Problem("error", "kind_version", f"kind={kind!r} requires OPFF 0.2.0"))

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
        attribution = fm.get("attribution")
        causal_refs = ("vendor_account", "product", "agreement", "invoice")
        if any(str(fm.get(field_name) or "").strip() for field_name in causal_refs) and not isinstance(
            attribution, dict
        ):
            p.append(
                Problem(
                    "error",
                    "attribution",
                    "transaction causal links require attribution evidence",
                )
            )
        if attribution is not None:
            if not isinstance(attribution, dict):
                p.append(Problem("error", "attribution", "attribution must be a map"))
            else:
                ast = str(attribution.get("status") or "")
                if ast not in ATTRIBUTION_STATUS:
                    p.append(
                        Problem(
                            "error",
                            "attribution.status",
                            f"attribution.status={ast!r} not in {sorted(ATTRIBUTION_STATUS)}",
                        )
                    )
                method = str(attribution.get("method") or "")
                if method not in ATTRIBUTION_METHODS:
                    p.append(
                        Problem(
                            "error",
                            "attribution.method",
                            f"attribution.method={method!r} not in {sorted(ATTRIBUTION_METHODS)}",
                        )
                    )
                actor = str(attribution.get("by") or "")
                if not actor or tier_of(actor) not in TIERS:
                    p.append(
                        Problem(
                            "error",
                            "attribution.by",
                            "attribution.by must start with human:, job: or agent:",
                        )
                    )
                if parse_iso_date(attribution.get("at")) is None:
                    p.append(Problem("error", "attribution.at", "attribution.at must be ISO"))
                evidence = attribution.get("evidence")
                if not isinstance(evidence, list) or not evidence or not all(
                    isinstance(item, str) and item.strip() for item in evidence
                ):
                    p.append(
                        Problem(
                            "error",
                            "attribution.evidence",
                            "attribution.evidence must be a non-empty list of OPFF ids",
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

    elif kind == "legal_entity":
        if not str(fm.get("legal_name") or "").strip():
            p.append(Problem("error", "legal_name", "legal_entity needs legal_name"))
        legal_form = str(fm.get("legal_form") or "")
        if legal_form not in LEGAL_FORMS:
            p.append(
                Problem("error", "legal_form", f"legal_form={legal_form!r} not in {sorted(LEGAL_FORMS)}")
            )
        status = str(fm.get("status") or "")
        if status not in LEGAL_ENTITY_STATUS:
            p.append(
                Problem(
                    "error", "status", f"status={status!r} not in {sorted(LEGAL_ENTITY_STATUS)}"
                )
            )

    elif kind == "vendor":
        if not str(fm.get("canonical_name") or "").strip():
            p.append(Problem("error", "canonical_name", "vendor needs canonical_name"))
        status = str(fm.get("status") or "")
        if status not in VENDOR_STATUS:
            p.append(Problem("error", "status", f"status={status!r} not in {sorted(VENDOR_STATUS)}"))
        aliases = fm.get("aliases")
        if aliases is not None and (
            not isinstance(aliases, list) or not all(isinstance(alias, str) for alias in aliases)
        ):
            p.append(Problem("error", "aliases", "vendor aliases must be a list of strings"))

    elif kind == "vendor_account":
        for field_name in ("vendor", "owner", "account_locator"):
            if not str(fm.get(field_name) or "").strip():
                p.append(Problem("error", field_name, f"vendor_account needs {field_name}"))
        status = str(fm.get("status") or "")
        if status not in VENDOR_ACCOUNT_STATUS:
            p.append(
                Problem(
                    "error",
                    "status",
                    f"status={status!r} not in {sorted(VENDOR_ACCOUNT_STATUS)}",
                )
            )
        credential_locator = fm.get("credential_locator")
        if credential_locator is not None and not str(credential_locator).strip():
            p.append(
                Problem(
                    "error",
                    "credential_locator",
                    "credential_locator if present must be a non-empty credential-plane pointer",
                )
            )

    elif kind == "product":
        for field_name in ("vendor", "name"):
            if not str(fm.get(field_name) or "").strip():
                p.append(Problem("error", field_name, f"product needs {field_name}"))
        status = str(fm.get("status") or "")
        if status not in PRODUCT_STATUS:
            p.append(
                Problem("error", "status", f"status={status!r} not in {sorted(PRODUCT_STATUS)}")
            )
        billing_model = str(fm.get("billing_model") or "")
        if billing_model not in BILLING_MODELS:
            p.append(
                Problem(
                    "error",
                    "billing_model",
                    f"billing_model={billing_model!r} not in {sorted(BILLING_MODELS)}",
                )
            )

    elif kind == "agreement":
        agreement_kind = str(fm.get("agreement_kind") or "")
        if agreement_kind not in AGREEMENT_KINDS:
            p.append(
                Problem(
                    "error",
                    "agreement_kind",
                    f"agreement_kind={agreement_kind!r} not in {sorted(AGREEMENT_KINDS)}",
                )
            )
        status = str(fm.get("status") or "")
        if status not in AGREEMENT_STATUS:
            p.append(
                Problem("error", "status", f"status={status!r} not in {sorted(AGREEMENT_STATUS)}")
            )
        for field_name in ("payer", "vendor"):
            if not str(fm.get(field_name) or "").strip():
                p.append(Problem("error", field_name, f"agreement needs {field_name}"))
        amount = fm.get("expected_amount")
        if amount is not None and (
            not isinstance(amount, dict) or _num(amount.get("value")) is None or not amount.get("currency")
        ):
            p.append(
                Problem("error", "expected_amount", "expected_amount needs {value, currency}")
            )
        products = fm.get("products")
        if products is not None and (
            not isinstance(products, list)
            or not products
            or not all(isinstance(product, str) and product.strip() for product in products)
        ):
            p.append(Problem("error", "products", "agreement products must be a non-empty list"))

    elif kind == "invoice":
        status = str(fm.get("status") or "")
        if status not in INVOICE_STATUS:
            p.append(
                Problem("error", "status", f"status={status!r} not in {sorted(INVOICE_STATUS)}")
            )
        for field_name in ("vendor", "vendor_account", "payer"):
            if not str(fm.get(field_name) or "").strip():
                p.append(Problem("error", field_name, f"invoice needs {field_name}"))
        if parse_iso_date(fm.get("issued_at")) is None:
            p.append(Problem("error", "issued_at", "invoice needs ISO issued_at"))
        period = fm.get("billing_period")
        if period is not None:
            if not isinstance(period, dict):
                p.append(Problem("error", "billing_period", "billing_period must be {start, end}"))
            else:
                start = parse_iso_date(period.get("start"))
                end = parse_iso_date(period.get("end"))
                if start is None or end is None:
                    p.append(
                        Problem("error", "billing_period", "billing_period needs ISO start and end")
                    )
                elif end < start:
                    p.append(Problem("error", "billing_period", "billing_period end precedes start"))
        source = fm.get("source")
        if not isinstance(source, dict):
            p.append(Problem("error", "source", "invoice needs source map"))
        else:
            for source_field in ("provider", "invoice_id"):
                if not str(source.get(source_field) or "").strip():
                    p.append(
                        Problem(
                            "error",
                            f"source.{source_field}",
                            f"invoice source.{source_field} required",
                        )
                    )
        total = fm.get("total")
        p.extend(check_money(total, "total"))
        currency = str(total.get("currency") or "") if isinstance(total, dict) else ""
        line_items = fm.get("line_items")
        line_sum = 0.0
        arithmetic_valid = bool(currency)
        if not isinstance(line_items, list) or not line_items:
            p.append(Problem("error", "line_items", "invoice needs non-empty line_items"))
            arithmetic_valid = False
        else:
            for index, item in enumerate(line_items):
                prefix = f"line_items[{index}]"
                if not isinstance(item, dict):
                    p.append(Problem("error", "line_items", f"{prefix} must be a map"))
                    arithmetic_valid = False
                    continue
                for item_field in ("description", "product"):
                    if not str(item.get(item_field) or "").strip():
                        p.append(
                            Problem("error", f"{prefix}.{item_field}", f"{prefix} needs {item_field}")
                        )
                amount = item.get("amount")
                money_problems = check_money(amount, f"{prefix}.amount", currency=currency or None)
                p.extend(money_problems)
                number = _num(amount.get("value")) if isinstance(amount, dict) else None
                if money_problems or number is None:
                    arithmetic_valid = False
                else:
                    line_sum += number
        tax_value = 0.0
        credit_value = 0.0
        for field_name in ("tax", "credits"):
            money = fm.get(field_name)
            if money is None:
                continue
            money_problems = check_money(
                money, field_name, currency=currency or None, nonnegative=True
            )
            p.extend(money_problems)
            number = _num(money.get("value")) if isinstance(money, dict) else None
            if money_problems or number is None:
                arithmetic_valid = False
            elif field_name == "tax":
                tax_value = number
            else:
                credit_value = number
        total_value = _num(total.get("value")) if isinstance(total, dict) else None
        if arithmetic_valid and total_value is not None and abs(
            line_sum + tax_value - credit_value - total_value
        ) > AMOUNT_TOL:
            p.append(
                Problem(
                    "error",
                    "invoice_total",
                    "invoice total must equal line items + tax - credits",
                )
            )

    elif kind == "entitlement":
        status = str(fm.get("status") or "")
        if status not in ENTITLEMENT_STATUS:
            p.append(
                Problem(
                    "error",
                    "status",
                    f"status={status!r} not in {sorted(ENTITLEMENT_STATUS)}",
                )
            )
        for field_name in ("agreement", "vendor_account", "product", "beneficiary"):
            if not str(fm.get(field_name) or "").strip():
                p.append(Problem("error", field_name, f"entitlement needs {field_name}"))
        features = fm.get("features")
        if features is not None and (
            not isinstance(features, list)
            or not all(isinstance(feature, str) and feature.strip() for feature in features)
        ):
            p.append(Problem("error", "features", "entitlement features must be strings"))
        start = parse_iso_date(fm.get("started_at")) if fm.get("started_at") is not None else None
        end = parse_iso_date(fm.get("ended_at")) if fm.get("ended_at") is not None else None
        if fm.get("started_at") is not None and start is None:
            p.append(Problem("error", "started_at", "started_at must be ISO"))
        if fm.get("ended_at") is not None and end is None:
            p.append(Problem("error", "ended_at", "ended_at must be ISO"))
        if start and end and end < start:
            p.append(Problem("error", "ended_at", "ended_at precedes started_at"))

    elif kind == "decision":
        status = str(fm.get("status") or "")
        if status not in DECISION_STATUS:
            p.append(Problem("error", "status", f"status={status!r} not in {sorted(DECISION_STATUS)}"))
        action = str(fm.get("action") or "")
        if action not in DECISION_ACTIONS:
            p.append(
                Problem("error", "action", f"action={action!r} not in {sorted(DECISION_ACTIONS)}")
            )
        subjects = fm.get("subjects")
        if not isinstance(subjects, list) or not subjects:
            p.append(Problem("error", "subjects", "decision needs a non-empty subjects list"))
        if not str(fm.get("reason") or "").strip():
            p.append(Problem("error", "reason", "decision needs reason"))

    elif kind == "outcome":
        status = str(fm.get("status") or "")
        if status not in OUTCOME_STATUS:
            p.append(Problem("error", "status", f"status={status!r} not in {sorted(OUTCOME_STATUS)}"))
        if not str(fm.get("decision") or "").strip():
            p.append(Problem("error", "decision", "outcome needs decision"))
        if not str(fm.get("observed_at") or "").strip():
            p.append(Problem("error", "observed_at", "outcome needs observed_at"))
        savings = fm.get("savings")
        if savings is not None and (
            not isinstance(savings, dict)
            or _num(savings.get("value")) is None
            or not savings.get("currency")
        ):
            p.append(Problem("error", "savings", "savings needs {value, currency}"))

    elif kind == "todo":
        status = str(fm.get("status") or "")
        if status not in TODO_STATUS:
            p.append(Problem("error", "status", f"status={status!r} not in {sorted(TODO_STATUS)}"))
        priority = str(fm.get("priority") or "")
        if priority not in TODO_PRIORITY:
            p.append(
                Problem("error", "priority", f"priority={priority!r} not in {sorted(TODO_PRIORITY)}")
            )
        if not str(fm.get("reason") or "").strip():
            p.append(Problem("error", "reason", "todo needs reason"))
        if not str(fm.get("next_action") or "").strip():
            p.append(Problem("error", "next_action", "todo needs next_action"))
        assigned_to = str(fm.get("assigned_to") or "")
        if assigned_to and tier_of(assigned_to) not in TIERS:
            p.append(
                Problem(
                    "error",
                    "assigned_to",
                    "todo assigned_to must start with human:, job: or agent:",
                )
            )

    elif kind == "interview":
        status = str(fm.get("status") or "")
        if status not in INTERVIEW_STATUS:
            p.append(
                Problem("error", "status", f"status={status!r} not in {sorted(INTERVIEW_STATUS)}")
            )
        for field_name in ("purpose", "scope"):
            if not str(fm.get(field_name) or "").strip():
                p.append(Problem("error", field_name, f"interview needs {field_name}"))
        for field_name in ("respondent", "interviewer"):
            actor = str(fm.get(field_name) or "")
            if not actor or tier_of(actor) not in TIERS:
                p.append(
                    Problem(
                        "error",
                        field_name,
                        f"interview {field_name} must start with human:, job: or agent:",
                    )
                )
        consent = str(fm.get("consent_status") or "")
        if consent not in CONSENT_STATUS:
            p.append(
                Problem(
                    "error",
                    "consent_status",
                    f"consent_status={consent!r} not in {sorted(CONSENT_STATUS)}",
                )
            )
        reuse = str(fm.get("reuse_policy") or "")
        if reuse not in REUSE_POLICY:
            p.append(
                Problem(
                    "error", "reuse_policy", f"reuse_policy={reuse!r} not in {sorted(REUSE_POLICY)}"
                )
            )

    elif kind == "interview_turn":
        turn_kind = str(fm.get("turn_kind") or "")
        if turn_kind not in INTERVIEW_TURN_KINDS:
            p.append(
                Problem(
                    "error",
                    "turn_kind",
                    f"turn_kind={turn_kind!r} not in {sorted(INTERVIEW_TURN_KINDS)}",
                )
            )
        sequence = fm.get("sequence")
        if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 1:
            p.append(Problem("error", "sequence", "interview_turn sequence must be a positive integer"))
        if not str(fm.get("interview") or "").strip():
            p.append(Problem("error", "interview", "interview_turn needs interview"))
        actor = str(fm.get("actor") or "")
        if not actor or tier_of(actor) not in TIERS:
            p.append(
                Problem("error", "actor", "interview_turn actor must start with human:, job: or agent:")
            )
        for field_name in ("content", "recorded_at"):
            if not str(fm.get(field_name) or "").strip():
                p.append(Problem("error", field_name, f"interview_turn needs {field_name}"))
        sensitivity = str(fm.get("sensitivity") or "")
        if sensitivity not in SENSITIVITY:
            p.append(
                Problem(
                    "error",
                    "sensitivity",
                    f"sensitivity={sensitivity!r} not in {sorted(SENSITIVITY)}",
                )
            )
        if turn_kind == "answer":
            if not str(fm.get("responds_to") or "").strip():
                p.append(Problem("error", "responds_to", "answer turn needs responds_to"))
            valid_from = fm.get("valid_from")
            if not valid_from or parse_iso_date(valid_from) is None:
                p.append(Problem("error", "valid_from", "answer turn needs ISO valid_from"))
        stale_after = fm.get("stale_after")
        if stale_after is not None and parse_iso_date(stale_after) is None:
            p.append(Problem("error", "stale_after", "stale_after must be an ISO date"))
        for field_name in ("targets", "claims"):
            value = fm.get(field_name)
            if value is not None and (
                not isinstance(value, list) or not all(isinstance(item, str) for item in value)
            ):
                p.append(
                    Problem("error", field_name, f"interview_turn {field_name} must be a list of strings")
                )

    elif kind == "external_record":
        source_system = str(fm.get("source_system") or "")
        if not EXTERNAL_SYSTEM_RE.fullmatch(source_system):
            p.append(
                Problem(
                    "error",
                    "source_system",
                    "external_record source_system must be a lowercase slug",
                )
            )
        for field_name in ("external_id", "record_type", "source_status"):
            if not str(fm.get(field_name) or "").strip():
                p.append(Problem("error", field_name, f"external_record needs {field_name}"))
        if parse_iso_date(fm.get("captured_at")) is None:
            p.append(Problem("error", "captured_at", "external_record needs ISO captured_at"))
        source_updated_at = fm.get("source_updated_at")
        if source_updated_at is not None and parse_iso_date(source_updated_at) is None:
            p.append(Problem("error", "source_updated_at", "source_updated_at must be ISO"))
        source_url = str(fm.get("source_url") or "")
        if source_url and not re.fullmatch(r"https://\S+", source_url):
            p.append(Problem("error", "source_url", "source_url must use https"))
        declared_hash = str(fm.get("snapshot_sha256") or "")
        if not SHA256_RE.fullmatch(declared_hash):
            p.append(
                Problem("error", "snapshot_sha256", "snapshot_sha256 must be 64 lowercase hex")
            )
        if text is not None:
            body = markdown_body(text)
            if not body.strip():
                p.append(Problem("error", "snapshot", "external_record needs a Markdown snapshot"))
            elif SHA256_RE.fullmatch(declared_hash):
                actual_hash = sha256(body.encode("utf-8")).hexdigest()
                if actual_hash != declared_hash:
                    p.append(
                        Problem(
                            "error",
                            "snapshot_sha256",
                            f"snapshot hash mismatch: declared {declared_hash}, actual {actual_hash}",
                        )
                    )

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
        "legal_entities": "legal_entity",
        "vendors": "vendor",
        "vendor_accounts": "vendor_account",
        "products": "product",
        "agreements": "agreement",
        "invoices": "invoice",
        "entitlements": "entitlement",
        "decisions": "decision",
        "outcomes": "outcome",
        "todos": "todo",
        "interviews": "interview",
        "interview_turns": "interview_turn",
        "external_records": "external_record",
    }
    ids: dict[str, Path] = {}
    id_kinds: dict[str, str] = {}
    id_frontmatter: dict[str, dict[str, Any]] = {}
    concepts: list[tuple[Path, dict[str, Any]]] = []
    counts: dict[str, int] = defaultdict(int)

    for dirname, expected_kind in kind_dirs.items():
        d = root / dirname
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.md")):
            text = f.read_text(encoding="utf-8", errors="replace")
            fm = parse_frontmatter(text)
            concepts.append((f, fm))
            probs = validate_concept(fm, strict=strict, text=text)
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
                    id_kinds[oid] = kind
                    id_frontmatter[oid] = fm
                counts[kind] += 1
            reports.append(Report(f, probs))

    reference_fields: dict[str, list[tuple[str, str | None, bool]]] = {
        "account": [("owner", "legal_entity", False)],
        "transaction": [
            ("for_entity", "legal_entity", False),
            ("vendor", "vendor", False),
            ("vendor_account", "vendor_account", False),
            ("product", "product", False),
            ("agreement", "agreement", False),
            ("invoice", "invoice", False),
        ],
        "recurring": [
            ("payer", "legal_entity", False),
            ("vendor", "vendor", False),
            ("vendor_account", "vendor_account", False),
            ("product", "product", False),
            ("agreement", "agreement", False),
        ],
        "vendor": [
            ("legal_entity", "legal_entity", False),
            ("supersedes", "vendor", False),
        ],
        "vendor_account": [
            ("vendor", "vendor", False),
            ("owner", "legal_entity", False),
            ("supersedes", "vendor_account", False),
        ],
        "product": [
            ("vendor", "vendor", False),
            ("supersedes", "product", False),
        ],
        "agreement": [
            ("payer", "legal_entity", False),
            ("vendor", "vendor", False),
            ("vendor_account", "vendor_account", False),
            ("products", "product", True),
            ("supersedes", "agreement", False),
        ],
        "invoice": [
            ("vendor", "vendor", False),
            ("vendor_account", "vendor_account", False),
            ("payer", "legal_entity", False),
            ("agreement", "agreement", False),
            ("supersedes", "invoice", False),
        ],
        "entitlement": [
            ("agreement", "agreement", False),
            ("vendor_account", "vendor_account", False),
            ("product", "product", False),
            ("beneficiary", "legal_entity", False),
            ("supersedes", "entitlement", False),
        ],
        "decision": [("subjects", None, True)],
        "outcome": [("decision", "decision", False)],
        "todo": [
            ("subjects", None, True),
            ("blocked_by", "todo", True),
            ("evidence", "external_record", True),
        ],
        "interview": [
            ("related_todo", "todo", False),
            ("subjects", None, True),
        ],
        "interview_turn": [
            ("interview", "interview", False),
            ("responds_to", "interview_turn", False),
        ],
        "external_record": [("subjects", None, True), ("supersedes", "external_record", False)],
    }
    for path, fm in concepts:
        probs: list[Problem] = []
        for field_name, expected_kind, many in reference_fields.get(str(fm.get("kind") or ""), []):
            raw = fm.get(field_name)
            refs = as_list(raw) if many else ([] if raw is None else [raw])
            for ref in refs:
                ref_id = str(ref or "")
                if not ref_id:
                    continue
                if ref_id not in ids:
                    probs.append(
                        Problem(
                            "error" if strict else "warn",
                            f"{field_name}_ref",
                            f"{field_name} {ref_id!r} not found in pack",
                        )
                    )
                elif expected_kind and id_kinds.get(ref_id) != expected_kind:
                    probs.append(
                        Problem(
                            "error",
                            f"{field_name}_kind",
                            f"{field_name} {ref_id!r} is {id_kinds.get(ref_id)!r}, "
                            f"expected {expected_kind!r}",
                        )
                    )
        if probs:
            for report in reports:
                if report.path.resolve() == path.resolve():
                    report.problems.extend(probs)
                    break

    # Causal links must agree across vendor, account, product, agreement, invoice, and payment.
    for path, fm in concepts:
        probs: list[Problem] = []
        kind = str(fm.get("kind") or "")

        if kind == "transaction":
            attribution = fm.get("attribution")
            if isinstance(attribution, dict):
                for evidence_id in as_list(attribution.get("evidence")):
                    if isinstance(evidence_id, str) and evidence_id and evidence_id not in ids:
                        probs.append(
                            Problem(
                                "error" if strict else "warn",
                                "attribution.evidence_ref",
                                f"attribution evidence {evidence_id!r} not found in pack",
                            )
                        )
                invoice_id = str(fm.get("invoice") or "")
                if (
                    invoice_id
                    and attribution.get("method") == "invoice_match"
                    and invoice_id not in as_list(attribution.get("evidence"))
                ):
                    probs.append(
                        Problem(
                            "error",
                            "attribution.invoice_evidence",
                            "invoice_match attribution must cite the linked invoice",
                        )
                    )
            invoice = id_frontmatter.get(str(fm.get("invoice") or ""))
            if invoice:
                for field_name in ("vendor", "vendor_account", "agreement"):
                    value = str(fm.get(field_name) or "")
                    invoice_value = str(invoice.get(field_name) or "")
                    if value and invoice_value and value != invoice_value:
                        probs.append(
                            Problem(
                                "error",
                                f"{field_name}_invoice_mismatch",
                                f"transaction {field_name} conflicts with linked invoice",
                            )
                        )
                product = str(fm.get("product") or "")
                invoice_products = {
                    str(item.get("product") or "")
                    for item in as_list(invoice.get("line_items"))
                    if isinstance(item, dict)
                }
                if product and product not in invoice_products:
                    probs.append(
                        Problem(
                            "error",
                            "product_invoice_mismatch",
                            "transaction product is not billed by linked invoice",
                        )
                    )

        elif kind == "agreement":
            vendor = str(fm.get("vendor") or "")
            vendor_account = id_frontmatter.get(str(fm.get("vendor_account") or ""))
            if vendor_account and str(vendor_account.get("vendor") or "") != vendor:
                probs.append(
                    Problem(
                        "error",
                        "vendor_account_vendor_mismatch",
                        "agreement vendor_account belongs to a different vendor",
                    )
                )
            for product_id in as_list(fm.get("products")):
                product = id_frontmatter.get(str(product_id or ""))
                if product and str(product.get("vendor") or "") != vendor:
                    probs.append(
                        Problem(
                            "error",
                            "product_vendor_mismatch",
                            f"agreement product {product_id!r} belongs to a different vendor",
                        )
                    )

        elif kind == "invoice":
            vendor = str(fm.get("vendor") or "")
            vendor_account_id = str(fm.get("vendor_account") or "")
            vendor_account = id_frontmatter.get(vendor_account_id)
            if vendor_account and str(vendor_account.get("vendor") or "") != vendor:
                probs.append(
                    Problem(
                        "error",
                        "vendor_account_vendor_mismatch",
                        "invoice vendor_account belongs to a different vendor",
                    )
                )
            agreement = id_frontmatter.get(str(fm.get("agreement") or ""))
            if agreement:
                for field_name in ("vendor", "payer", "vendor_account"):
                    invoice_value = str(fm.get(field_name) or "")
                    agreement_value = str(agreement.get(field_name) or "")
                    if agreement_value and invoice_value != agreement_value:
                        probs.append(
                            Problem(
                                "error",
                                f"agreement_{field_name}_mismatch",
                                f"invoice {field_name} conflicts with linked agreement",
                            )
                        )
            for index, item in enumerate(as_list(fm.get("line_items"))):
                if not isinstance(item, dict):
                    continue
                product_id = str(item.get("product") or "")
                product = id_frontmatter.get(product_id)
                if product_id and product is None:
                    probs.append(
                        Problem(
                            "error" if strict else "warn",
                            "line_item_product_ref",
                            f"line_items[{index}] product {product_id!r} not found in pack",
                        )
                    )
                elif product_id and id_kinds.get(product_id) != "product":
                    probs.append(
                        Problem(
                            "error",
                            "line_item_product_kind",
                            f"line_items[{index}] product is {id_kinds.get(product_id)!r}, expected 'product'",
                        )
                    )
                elif product and str(product.get("vendor") or "") != vendor:
                    probs.append(
                        Problem(
                            "error",
                            "line_item_product_vendor_mismatch",
                            f"line_items[{index}] product belongs to a different vendor",
                        )
                    )

        elif kind == "entitlement":
            agreement = id_frontmatter.get(str(fm.get("agreement") or ""))
            if agreement:
                vendor_account = str(fm.get("vendor_account") or "")
                agreement_account = str(agreement.get("vendor_account") or "")
                if agreement_account and vendor_account != agreement_account:
                    probs.append(
                        Problem(
                            "error",
                            "vendor_account_agreement_mismatch",
                            "entitlement vendor_account conflicts with linked agreement",
                        )
                    )
                products = as_list(agreement.get("products"))
                if products and str(fm.get("product") or "") not in products:
                    probs.append(
                        Problem(
                            "error",
                            "product_agreement_mismatch",
                            "entitlement product is not covered by linked agreement",
                        )
                    )

        if probs:
            for report in reports:
                if report.path.resolve() == path.resolve():
                    report.problems.extend(probs)
                    break

    invoice_sources: dict[tuple[str, str], list[tuple[Path, dict[str, Any]]]] = defaultdict(list)
    for path, fm in concepts:
        if str(fm.get("kind") or "") != "invoice" or not isinstance(fm.get("source"), dict):
            continue
        source = fm["source"]
        key = (str(source.get("provider") or ""), str(source.get("invoice_id") or ""))
        if all(key):
            invoice_sources[key].append((path, fm))
        prior = id_frontmatter.get(str(fm.get("supersedes") or ""))
        if prior and isinstance(prior.get("source"), dict):
            prior_key = (
                str(prior["source"].get("provider") or ""),
                str(prior["source"].get("invoice_id") or ""),
            )
            if key != prior_key:
                for report in reports:
                    if report.path.resolve() == path.resolve():
                        report.problems.append(
                            Problem(
                                "error",
                                "invoice_source_changed",
                                "superseding invoice must retain source provider and invoice_id",
                            )
                        )
                        break

    for key, members in invoice_sources.items():
        roots = [(path, fm) for path, fm in members if not fm.get("supersedes")]
        if len(roots) <= 1:
            continue
        for path, _ in roots:
            for report in reports:
                if report.path.resolve() == path.resolve():
                    report.problems.append(
                        Problem(
                            "error",
                            "invoice_source_duplicate",
                            f"source invoice {key!r} has multiple unsuperseded records",
                        )
                    )
                    break

    turn_sequences: dict[tuple[str, int], Path] = {}
    for path, fm in concepts:
        if str(fm.get("kind") or "") != "interview_turn":
            continue
        probs: list[Problem] = []
        interview_id = str(fm.get("interview") or "")
        sequence = fm.get("sequence")
        if interview_id and isinstance(sequence, int) and not isinstance(sequence, bool):
            key = (interview_id, sequence)
            if key in turn_sequences:
                probs.append(
                    Problem(
                        "error",
                        "sequence_duplicate",
                        f"interview sequence {sequence} already used by {turn_sequences[key]}",
                    )
                )
            else:
                turn_sequences[key] = path
        if str(fm.get("turn_kind") or "") == "answer":
            question = id_frontmatter.get(str(fm.get("responds_to") or ""))
            if question and str(question.get("turn_kind") or "") != "question":
                probs.append(
                    Problem("error", "responds_to_kind", "answer responds_to must reference a question")
                )
        if probs:
            for report in reports:
                if report.path.resolve() == path.resolve():
                    report.problems.extend(probs)
                    break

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
                probs = validate_concept(fm, strict=strict, text=text)
            probs.extend(check_secrets(text))
            reports.append(Report(f, probs))
        return reports
    if path.is_file():
        text = path.read_text(encoding="utf-8", errors="replace")
        fm = parse_frontmatter(text)
        if path.name == "index.md" or str(fm.get("type") or "") == FACE_TYPE:
            probs = validate_face(fm, strict=strict)
        else:
            probs = validate_concept(fm, strict=strict, text=text)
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
    assert "opff_version" not in errs(face(opff_version="0.1.1"), face_role=True)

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
    assert "opff_version" not in errs(txn(opff_version="0.1.1"))

    legal_entity = {
        "okf_version": OKF_VERSION,
        "opff_version": OPFF_VERSION,
        "profile": "opff",
        "type": "finance-concept",
        "kind": "legal_entity",
        "opff_id": "opff:demo:legal-entity:test",
        "title": "Test LLC",
        "legal_name": "Test LLC",
        "legal_form": "llc",
        "status": "active",
    }
    assert not errs(legal_entity), errs(legal_entity)
    assert "legal_form" in errs({**legal_entity, "legal_form": "vendor"})
    assert "kind_version" in errs({**legal_entity, "opff_version": "0.1.1"})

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

    refs = parse_frontmatter(
        """---
subjects:
  - opff:demo:agreement:storage-unit
---
"""
    )
    assert refs["subjects"] == ["opff:demo:agreement:storage-unit"], refs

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
