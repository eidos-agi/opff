# OPFF v0.2.0 (draft) — Open Personal Finance Format

**An additive profile of [OKF v0.2](https://github.com/eidos-agi/okflify).** Every OPFF document
is a valid OKF document. Renderers that know only OKF display it correctly and ignore profile keys.

If a requirement conflicts with OKF v0.2, **OKF wins for base structure**. OPFF only adds
required frontmatter, pack layout conventions, and finance gates.

Read **[INTENTION.md](INTENTION.md)** first — including the **import-class vs judgment-class** split.

```yaml
---
okf_version: "0.2"
opff_version: "0.2.0"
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
  legal_entities/          # finance.legal_entity actors
    *.md
  vendors/                 # finance.vendor relationships
    *.md
  vendor_accounts/         # customer-side identities at vendors; never credentials
    *.md
  products/                # vendor offerings and billing models
    *.md
  agreements/              # finance.agreement commitments
    *.md
  invoices/                # immutable vendor billing facts and periods
    *.md
  entitlements/            # what agreements currently provide
    *.md
  decisions/               # additive proposed/authorized interventions
    *.md
  outcomes/                # measured effects of decisions
    *.md
  todos/                   # known unfinished management work
    *.md
  interviews/              # durable human-learning sessions
    *.md
  interview_turns/         # append-only questions and answers
    *.md
  external_records/        # immutable snapshots imported from task/workflow systems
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
| `opff_version` | MUST | `"0.2.0"` (this profile) |
| `profile` | MUST | `opff` |
| `type` | MUST | `household` |
| `opff_id` | MUST | Stable id `opff:<pack>:…` |
| `title` | MUST | Display title |
| `status` | MUST | `bootstrap` \| `importing` \| `reconciling` \| `operating` \| `archived` |
| `plane` | MUST | `personal` |
| `verified` | SHOULD | OKF trust block (`by`, `at`, `method`, optional `stale_after`) |
| `imports` | MAY | Declared external pack closures |
| `policy` | MAY | List of pinned EMF refs |
| `research` | MAY | List of pinned ORF refs |
| `non_goals` | SHOULD | Explicit exclusions |

`plane` values other than `personal` are **errors** — work/finance warehouse packs use other profiles.

---

## 5. Concept kinds (v0.2.0)

All concept documents use:

| Field | Required | Meaning |
|-------|----------|---------|
| `okf_version` | MUST | `"0.2"` |
| `opff_version` | MUST | `"0.2.0"` for v0.2 kinds; the validator remains compatible with v0.1.1 packs |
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
| `owner` | MAY | `opff_id` of the owning `legal_entity` |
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
| `for_entity` | MAY | `opff_id` of the `legal_entity` bearing the transaction |
| `vendor` | MAY | `opff_id` of the commercial counterparty |
| `vendor_account` | MAY | `opff_id` of the customer relationship billed by the vendor |
| `product` | MAY | `opff_id` of the billed offering |
| `agreement` | MAY | `opff_id` explaining why the transaction exists |
| `invoice` | MAY | `opff_id` of the invoice this payment settles |
| `attribution` | MUST when `vendor_account`, `product`, `agreement`, or `invoice` is present | Reviewable causal-link evidence; see below |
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

**`attribution` (judgment-class causal linkage):**

| Field | Required | Meaning |
|-------|----------|---------|
| `status` | MUST | `suggested` \| `confirmed` \| `disputed` |
| `method` | MUST | `import` \| `invoice_match` \| `rule` \| `human` \| `agent_suggested` |
| `by` | MUST | `human:` / `job:` / `agent:` actor |
| `at` | MUST | ISO date or timestamp |
| `evidence` | MUST | Non-empty list of OPFF evidence ids, normally the linked invoice or an `external_record` |

`merchant`, vendor aliases, amount similarity, and a payment-account change do not prove separate subscriptions. A producer MUST NOT assert duplicate billing unless two settled transactions have `confirmed` attribution to the same agreement or vendor-account/product combination and evidence identifies overlapping billing periods.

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
| `payer` | MAY | Related `legal_entity` |
| `vendor` | MAY | Related `vendor` |
| `agreement` | MAY | Related `agreement` |
| `vendor_account` | MAY | Related customer relationship at the vendor |
| `product` | MAY | Related billed offering |

### 5.6 `legal_entity`

A financial actor that can own accounts, enter agreements, owe, receive, or authorize. It is not a vendor relationship.

| Field | Required | Meaning |
|-------|----------|---------|
| `legal_name` | MUST | Name of the person or juridical body |
| `legal_form` | MUST | `natural_person` \| `llc` \| `corporation` \| `partnership` \| `trust` \| `nonprofit` \| `other` |
| `status` | MUST | `proposed` \| `active` \| `inactive` \| `dissolved` |
| `jurisdiction` | MAY | Applicable jurisdiction without tax identifiers |

### 5.7 `vendor`

A commercial counterparty relationship. If its juridical identity is known, `legal_entity` may link to a separate legal-entity record; the records do not merge.

| Field | Required | Meaning |
|-------|----------|---------|
| `canonical_name` | MUST | Normalized commercial name |
| `status` | MUST | `observed` \| `active` \| `inactive` \| `merged` |
| `aliases` | MAY | Merchant descriptors and known display aliases |
| `legal_entity` | MAY | Separate juridical identity behind the vendor relationship |
| `supersedes` | MAY | Prior vendor record replaced additively |

Aliases are discovery hints. Two descriptors do not establish two vendors, vendor accounts, products, or agreements.

### 5.8 `vendor_account`

The customer-side relationship at a vendor. It is neither a bank `account` nor a credential container.

| Field | Required | Meaning |
|-------|----------|---------|
| `vendor` | MUST | Commercial counterparty |
| `owner` | MUST | `legal_entity` responsible for this vendor account |
| `status` | MUST | `observed` \| `active` \| `closed` |
| `account_locator` | MUST | Non-secret vendor customer id, masked email, or durable human label |
| `credential_locator` | MAY | Credential-plane pointer only; never a token, password, or session material |
| `supersedes` | MAY | Prior vendor-account revision |

### 5.9 `product`

A vendor offering that explains what is being purchased. Products are vendor-scoped; a merchant descriptor is not a product.

| Field | Required | Meaning |
|-------|----------|---------|
| `vendor` | MUST | Vendor selling the product |
| `name` | MUST | Product or plan name |
| `status` | MUST | `observed` \| `active` \| `inactive` \| `discontinued` |
| `billing_model` | MUST | `recurring` \| `usage` \| `one_time` \| `hybrid` \| `other` |
| `service_code` | MAY | Non-secret vendor product/price code |
| `supersedes` | MAY | Prior product revision |

### 5.10 `agreement`

Connects a payer legal entity to a vendor and records the commitment that explains recurring or individual payments.

| Field | Required | Meaning |
|-------|----------|---------|
| `agreement_kind` | MUST | `subscription` \| `membership` \| `lease` \| `service` \| `insurance` \| `loan` \| `employment` \| `other` |
| `status` | MUST | `observed` \| `active` \| `paused` \| `ended` \| `disputed` |
| `payer` | MUST | `legal_entity` responsible for the agreement |
| `vendor` | MUST | Commercial counterparty |
| `vendor_account` | MAY | Customer relationship under which the agreement exists |
| `products` | MAY | Non-empty list of products covered by the agreement |
| `expected_amount` | MAY | `{value, currency}` |
| `interval` | MAY | Expected cadence |
| `started_at`, `ended_at` | MAY | Known agreement dates |
| `supersedes` | MAY | Prior agreement revision |

### 5.11 `invoice`

An immutable vendor billing fact. It identifies what was billed and for which period; a bank transaction alone does not.

| Field | Required | Meaning |
|-------|----------|---------|
| `status` | MUST | `observed` \| `issued` \| `paid` \| `void` \| `refunded` \| `disputed` |
| `vendor` | MUST | Billing vendor |
| `vendor_account` | MUST | Customer relationship billed |
| `payer` | MUST | Responsible `legal_entity` |
| `agreement` | MAY | Agreement producing the invoice |
| `issued_at` | MUST | ISO date or timestamp |
| `billing_period` | MAY | `{start, end}` ISO dates, inclusive |
| `source` | MUST | `{provider, invoice_id}` immutable vendor/import identity |
| `line_items` | MUST | Non-empty list of `{description, product, amount: {value, currency}}` |
| `tax` | MAY | Non-negative `{value, currency}` |
| `credits` | MAY | Non-negative `{value, currency}` subtracted from line items and tax |
| `total` | MUST | `{value, currency}`; must equal line items + tax - credits |
| `supersedes` | MAY | Prior invoice revision; never rewrite the source invoice id |

### 5.12 `entitlement`

What an agreement grants to a beneficiary. This keeps “what can be used” separate from “what was charged.”

| Field | Required | Meaning |
|-------|----------|---------|
| `status` | MUST | `observed` \| `active` \| `suspended` \| `ended` |
| `agreement` | MUST | Agreement granting access |
| `vendor_account` | MUST | Vendor account holding access |
| `product` | MUST | Product granted |
| `beneficiary` | MUST | `legal_entity` receiving the entitlement |
| `features` | MAY | Non-secret list of included capabilities or limits |
| `started_at`, `ended_at` | MAY | Known effective dates |
| `supersedes` | MAY | Prior entitlement revision |

### 5.13 `decision`

An additive proposal or authorized intervention. A decision never erases its subjects.

| Field | Required | Meaning |
|-------|----------|---------|
| `status` | MUST | `proposed` \| `approved` \| `rejected` \| `executed` \| `superseded` |
| `action` | MUST | `review` \| `cancel` \| `renegotiate` \| `consolidate` \| `switch` \| `dispute` \| `other` |
| `subjects` | MUST | Non-empty list of referenced OPFF objects |
| `reason` | MUST | Why the decision exists |
| `decided_at` | MAY | Decision timestamp |
| `supersedes` | MAY | Prior decision replaced additively |

### 5.14 `outcome`

Records observed evidence after a decision. It separates proposed savings from measured savings.

| Field | Required | Meaning |
|-------|----------|---------|
| `status` | MUST | `pending` \| `observed` \| `confirmed` \| `failed` |
| `decision` | MUST | Referenced `decision` |
| `observed_at` | MUST | Observation date or timestamp |
| `savings` | MAY | `{value, currency, period?}` measured from evidence |
| `evidence` | MAY | Evidence references or bounded descriptions |

### 5.15 `todo`

Preserves known unfinished management work so it transfers with the financial context. Completion, cancellation, and replacement change status additively; the TODO document is not physically deleted.

| Field | Required | Meaning |
|-------|----------|---------|
| `status` | MUST | `open` \| `blocked` \| `done` \| `cancelled` \| `superseded` |
| `priority` | MUST | `high` \| `medium` \| `low` |
| `reason` | MUST | Why the work matters |
| `next_action` | MUST | Smallest concrete next action |
| `assigned_to` | MAY | `human:` \| `job:` \| `agent:` actor |
| `subjects` | MAY | Related OPFF objects |
| `blocked_by` | MAY | Related TODO ids |
| `due_at` | MAY | Due date or timestamp |
| `supersedes` | MAY | Prior TODO replaced additively |

### 5.16 `interview`

A durable human-learning session tied to a purpose, scope, and optional TODO. Completed interviews remain part of the pack.

| Field | Required | Meaning |
|-------|----------|---------|
| `status` | MUST | `open` \| `paused` \| `completed` \| `abandoned` |
| `purpose` | MUST | What uncertainty the interview resolves |
| `scope` | MUST | Allowed subject boundary |
| `respondent` | MUST | `human:` / `job:` / `agent:` actor answering |
| `interviewer` | MUST | Actor asking questions |
| `consent_status` | MUST | `pending` \| `granted` \| `withdrawn` |
| `reuse_policy` | MUST | `durable` \| `durable_restricted` |
| `related_todo` | MAY | TODO this interview advances |
| `subjects` | MAY | Related OPFF objects |

### 5.17 `interview_turn`

One append-only question or answer. Answers remain reusable evidence and never silently rewrite canonical facts.

| Field | Required | Meaning |
|-------|----------|---------|
| `interview` | MUST | Parent `interview` |
| `sequence` | MUST | Unique positive integer within the interview |
| `turn_kind` | MUST | `question` \| `answer` |
| `actor` | MUST | Actor who supplied the turn |
| `content` | MUST | Original question or answer |
| `recorded_at` | MUST | Timestamp captured |
| `sensitivity` | MUST | `personal` \| `restricted` \| `credential_pointer_only` |
| `responds_to` | MUST for answer | Question turn answered |
| `valid_from` | MUST for answer | Date the answer became applicable |
| `stale_after` | MAY | Date after which reconfirmation is needed |
| `targets` | MAY | Structured fields the turn seeks or informs |
| `claims` | MAY | Structured claims extracted from the answer |
| `supersedes` | MAY | Prior answer corrected additively |

Before asking a question, an agent MUST search prior answer turns and verified claims. It reuses a valid answer, asks only for reconfirmation when stale, and presents conflicts rather than silently choosing one. Secrets remain on the credential plane; interview turns hold locators only.

### 5.18 `external_record`

An immutable, bounded snapshot of finance-relevant context imported from an external task or workflow system. OPFF carries the snapshot so an agent does not need live access to the source system to understand the financial state.

| Field | Required | Meaning |
|-------|----------|---------|
| `source_system` | MUST | Lowercase source slug such as `linear` |
| `external_id` | MUST | Immutable identifier in that system |
| `record_type` | MUST | Source record type such as `issue` |
| `source_status` | MUST | Status observed at capture time |
| `source_url` | MAY | HTTPS locator for operator convenience, not pack authority |
| `captured_at` | MUST | ISO date or timestamp when captured |
| `source_updated_at` | MAY | Last source update observed during capture |
| `snapshot_sha256` | MUST | SHA-256 of the exact UTF-8 Markdown body |
| `subjects` | MAY | OPFF objects explained by the external record |
| `supersedes` | MAY | Prior snapshot of the same external record |

The Markdown body MUST contain enough bounded source context to remain useful offline. Its hash covers bytes after the closing frontmatter delimiter, excluding leading newline separators and including the final newline. A later source update appends a new `external_record` with `supersedes`; it never rewrites or deletes the prior snapshot. Secrets and credential material remain prohibited.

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
- Ending an agreement, removing a vendor from active use, or reversing a decision adds a new record or superseding revision; canonical files do not disappear.
- Vendor accounts, products, invoices, and entitlements follow the same additive supersession rule. Invoice source ids are immutable.
- External workflow history is captured as immutable `external_record` snapshots; source URLs are locators, not authority.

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

## 11. Out of scope (v0.2)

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
- This document describes the **0.2.0 draft**. The validator also accepts v0.1.1 packs for migration and transfer.
