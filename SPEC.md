# OPFF v0.1.1 — Open Personal Finance Format

**An additive profile of [OKF v0.2](https://github.com/eidos-agi/okflify).** Every OPFF document
is a valid OKF document. Renderers that know only OKF display it correctly and ignore profile keys.

If a requirement conflicts with OKF v0.2, **OKF wins for base structure**. OPFF only adds
required frontmatter, pack layout conventions, and finance gates.

Read **[INTENTION.md](INTENTION.md)** first — including the **import-class vs judgment-class** split.

```yaml
---
okf_version: "0.2"
opff_version: "0.1.1"
profile: opff
type: household
opff_id: opff:demo:household
title: "Demo household (fictional)"
status: operating
plane: personal
imports: []
policy: []          # optional emf:<pack>:<object>@<rev>
research: []        # optional orf:<pack>:<object>@<rev>
non_goals: ["real bank credentials", "tax advice as ledger fact"]
verified:
  by: human:daniel
  at: 2026-08-08
  method: "public fixture — no real finances"
  stale_after: 2027-08-08
---
```

---

## 1. Why OPFF exists (measured failures)

| Failure | Therefore |
|---------|-----------|
| Agents treat Plaid category as settled truth | Separate **import**, **suggestion**, and **accepted** category with provenance |
| Chat or product UI becomes the system of record | **Pack documents** are authority; projections are optional |
| Personal money leaks into work warehouses | Explicit `plane: personal` + INTENTION boundary |
| “Learning” is a black-box model | Learning = versioned **`categorization_rule`** docs under review |
| Forecasts and research quietly rewrite the ledger | EMF / ORF stay external; OPFF holds ledger facts only |
| Secret tokens in markdown | Credential-plane locators only; secret-ish strings fail validation |
| Unbalanced “double entry” prose | Optional `postings` must sum to zero per currency |
| Import rail and judgment rail silently merged | Keep **source.*** immutable; put queue state in **`review`**, not rewrite |
| Accounts “look fine” while feed is stale | Operating packs: asset/liability **`verified.stale_after`** freshness |
| Institution item vs transaction id collapsed | Optional **`source.item_id`** next to immutable **`transaction_id`** |

---

## 2. Relationship to siblings

```
OKF v0.2
├── EMF    — intent / policy / durable memory
├── ORF    — research / investigation packs
├── OPF    — product graph (optional consumer of OPFF)
├── ODFW   — spreadsheet → bronze warehouse proof (work data, not personal)
├── ODDF   — capital diligence
└── OPFF   — personal finance packs (this profile)
```

**Compose, don't merge.**

| External pin (optional) | Field on face or concept | Profile |
|-------------------------|--------------------------|---------|
| Policy / intent | `policy` | EMF only |
| Research | `research` | ORF only |
| Product | `product` | OPF only |

Pinned form (same spirit as OPF):

```text
emf:<pack>:<object>@<revision>
orf:<pack>:<object>@<revision>
opf:<pack>:<object>@<revision>
okf:<pack>:<object>@<revision>
```

Pack-level `imports` lists allowed closures:

```text
emf:<pack>@<revision>
orf:<pack>@<revision>
opf:<pack>@<revision>
okf:<pack>@<revision>
```

The validator checks **syntax and declaration**, not remote content.

---

## 3. Bundle unit and layout

**Unit of distribution: one household pack** (one personal finance life or a clearly scoped slice).

```
path/to/household/
  index.md                 # REQUIRED face (type: household)
  log.md                   # REQUIRED append-only timeline (OKF)
  accounts/                # finance.account concepts
    *.md
  transactions/            # finance.transaction concepts
    *.md
  categories/              # finance.category concepts
    *.md
  rules/                   # finance.categorization_rule concepts
    *.md
  recurring/               # optional finance.recurring
    *.md
  evidence/                # optional receipts, statements (no secrets)
  projections/             # optional derived exports (never authority)
```

Producers MAY keep packs under a private path (e.g. reevux-managed personal storage). **Never** commit real packs into this protocol repository.

---

## 4. Pack face (`index.md`) — required fields

| Field | Required | Meaning |
|-------|----------|---------|
| `okf_version` | MUST | `"0.2"` |
| `opff_version` | MUST | `"0.1.0"` (this profile) |
| `profile` | MUST | `opff` |
| `type` | MUST | `household` |
| `opff_id` | MUST | Stable id `opff:<pack>:…` |
| `title` | MUST | Display title |
| `status` | MUST | `bootstrap` \| `importing` \| `reconciling` \| `operating` \| `archived` |
| `plane` | MUST | `personal` (only allowed value in v0.1) |
| `verified` | SHOULD | OKF trust block (`by`, `at`, `method`, optional `stale_after`) |
| `imports` | MAY | Declared external pack closures |
| `policy` | MAY | List of pinned EMF refs |
| `research` | MAY | List of pinned ORF refs |
| `non_goals` | SHOULD | Explicit exclusions |

`plane` values other than `personal` are **errors** in v0.1 — work/finance warehouse packs use other profiles.

---

## 5. Concept kinds (v0.1.1)

All concept documents use:

| Field | Required | Meaning |
|-------|----------|---------|
| `okf_version` | MUST | `"0.2"` |
| `opff_version` | MUST | `"0.1.1"` (this profile line; older X.Y.Z warns) |
| `profile` | MUST | `opff` |
| `type` | MUST | `finance-concept` |
| `kind` | MUST | one of the kinds below |
| `opff_id` | MUST | Stable `opff:<pack>:…` id |
| `title` | MUST | Display title |

### 5.1 `account`

| Field | Required | Meaning |
|-------|----------|---------|
| `account_class` | MUST | `asset` \| `liability` \| `equity` \| `income` \| `expense` |
| `currency` | MUST | ISO 4217 (e.g. `USD`) |
| `institution` | SHOULD | Display name (fictional in public packs) |
| `mask` | MAY | Last-4 only |
| `source` | SHOULD | `{provider, account_id, item_id?, …}` |
| `balance` | MAY | `{value, currency, as_of}` |
| `verified.stale_after` | SHOULD for asset/liability when pack is `operating` | ISO date — after this, treat balance/import as stale |

When the household face is `operating`:

- asset/liability accounts **SHOULD** set `verified.stale_after` (warning if missing).  
- If `verified.stale_after` is a date **strictly before today** (UTC date), the validator **warns** (errors under `--strict`).

### 5.2 `transaction`

| Field | Required | Meaning |
|-------|----------|---------|
| `posted_at` | MUST | ISO date or datetime |
| `amount` | MUST | `{value, currency}` — signed; expenses negative by convention |
| `account` | MUST | `opff_id` of an `account` in this pack |
| `status` | MUST | Import clearance: `pending` \| `cleared` \| `reconciled` |
| `source` | MUST | Map — see below |
| `merchant` | SHOULD | Normalized merchant string |
| `category` | MAY | `opff_id` of accepted category |
| `categorization` | MAY | `{method, rule, confidence, reviewed}` |
| `postings` | SHOULD | Balanced legs (see §6) |
| `review` | MAY | Judgment queue — see below |

**`source` (import-class facts — immutable keys):**

| Field | Required | Meaning |
|-------|----------|---------|
| `provider` | MUST | e.g. `plaid`, `csv`, `manual` |
| `transaction_id` | MUST | Opaque provider transaction id — **never rewrite** |
| `item_id` | MAY | Opaque institution/item id (when the import rail has one) |
| `account_id` | MAY | Opaque provider account id |

**`review` (judgment-class — does not change `source`):**

| Field | Required if `review` present | Meaning |
|-------|------------------------------|---------|
| `status` | MUST | `unreconciled` \| `needs_human` \| `reconciled` |
| `reviewed_at` | MAY | ISO datetime |
| `by` | MAY | `human:` / `job:` / `agent:` actor |

`categorization.method`: `plaid_default` \| `rule` \| `human` \| `agent_suggested`.

Do **not** use `review` to overwrite amount, `posted_at`, or `source.transaction_id`.
### 5.3 `category`

| Field | Required | Meaning |
|-------|----------|---------|
| `path` | MUST | Dotted path e.g. `food_and_drink.groceries` |
| `parent` | MAY | Parent category id |

### 5.4 `categorization_rule`

| Field | Required | Meaning |
|-------|----------|---------|
| `status` | MUST | `proposed` \| `active` \| `deprecated` |
| `match` | MUST | Map of matchers (at least one of `merchant_pattern`, `account`, amount bounds) |
| `then` | MUST | `{category, confidence?}` |
| `evidence` | SHOULD | Transaction ids that justified the rule |
| `supersedes` | MAY | Prior rule id |

### 5.5 `recurring`

| Field | Required | Meaning |
|-------|----------|---------|
| `stream_kind` | MUST | `subscription` \| `bill` \| `paycheck` \| `transfer` \| `other` |
| `interval` | MUST | e.g. `monthly`, `weekly`, `yearly`, or ISO-8601 duration |
| `account` | SHOULD | Related account id |
| `expected_amount` | MAY | `{value, currency}` |
| `next_expected` | MAY | ISO date |

---

## 6. Postings (double-entry without a database)

When `postings` is present on a transaction:

1. At least two legs.  
2. Each leg: `{account, amount: {value, currency}}`.  
3. For each currency, sum of `amount.value` **must be 0** (tolerance `1e-9`).  
4. Validator fails closed if unparseable.

Example:

```yaml
postings:
  - account: opff:demo:account:checking
    amount: {value: -86.42, currency: USD}
  - account: opff:demo:account:expenses-groceries
    amount: {value: 86.42, currency: USD}
```

---

## 7. Immutability and supersession

- `source.transaction_id` identifies an imported fact; optional `source.item_id` scopes the institution connection.  
- Do not rewrite history in place for amount/date/source ids.  
- Corrections: new document with `supersedes: <old opff_id>` **or** explicit `review` / categorization that do **not** change source ids.  
- Rules use the same supersession pattern.

---

## 8. Trust and secrets

- OKF trust ladder: `human:` > `job:` > `agent:`.  
- `verified.by` MUST use that prefix when present.  
- Documents MUST NOT contain password assignments, private keys, or `scheme://user:pass@host` URLs.  
- Credential locators (e.g. Knox kind names) are fine.

---

## 9. Lifecycle (household face)

| Status | Meaning |
|--------|---------|
| `bootstrap` | Pack shell only |
| `importing` | Feeds landing; not yet trustworthy for decisions |
| `reconciling` | Human/agent review of categories and balances |
| `operating` | Pack is the live personal record (still local-first) |
| `archived` | Frozen; no further imports |

Strict mode: `operating` requires at least one `account` and one `transaction` document.

---

## 10. Validation

```bash
python3 -m opff.validate --selftest
python3 -m opff.validate path/to/pack
python3 -m opff.validate --strict path/to/pack
```

- Draft (default): warnings allowed.  
- `--strict`: warnings become errors (publication gate).  
- Stdlib only — no PyYAML dependency.

---

## 11. Out of scope (v0.1)

- Live Plaid API client (importer is separate software)  
- Tax filing, broker APIs as core kinds (later)  
- Multi-household multi-user ACL  
- Replacing Beancount / Ledger CLI  
- Capital diligence verdicts (ODDF)  
- Warehouse bronze proof (ODFW)

---

## 12. Optional import-class export

Exporters that project an external import store into OPFF (for example a local sync database) MUST:

1. Redact balances/tokens by default when writing non-private destinations.  
2. Preserve opaque `transaction_id` / `item_id` shapes without inventing new semantics.  
3. Produce packs that pass `python3 -m opff.validate --strict`.  

A sketch lives at [`tools/dally_export_opff.py`](tools/dally_export_opff.py) (demo/redacted only in this protocol repo). **The exporter is not part of the pack contract** — packs remain valid without it.

---

## 13. Versioning

- `okf_version` stays on the OKF line (`0.2`).  
- `opff_version` is X.Y.Z; minor bumps add optional fields; major bumps may change gates.  
- This document describes **0.1.1**.
