# OPFF vNext: transferable financial knowledge pack

**Status:** design artifact only. Not SPEC. Not an implementation claim.

## Decision

OPFF should be the complete, portable source-of-truth packet for a person's or
household's finances. The folders are one knowledge system, not separate
products. Their subdivision exists so humans and agents can find and validate
bounded parts without loading the entire financial life into one context window.

The vNext design has five non-negotiable properties:

1. Canonical records are immutable after commit.
2. Correction, supersession, merger, and removal happen by adding records.
3. Source observations and judgments are separate records with separate writers.
4. Tally owns the one canonical commit path; Dally and agents submit proposals.
5. Code and credentials are host capabilities, not pack contents.

This is a wholesale model correction, not another exporter feature.

## Current-state findings

The present branch proves useful pieces, but not the target system.

- `SPEC.md` has useful finance nouns: legal entities, vendors, vendor accounts,
  products, agreements, invoices, entitlements, decisions, outcomes, TODOs,
  interviews, and external records.
- `opff/validate.py` proves that a stdlib validator can enforce cross-document
  references, source identity, invoice reconciliation, and double-entry.
- `opff/engine.py` prevents a pack from selecting an executable or supplying
  argv. It validates the protocol first and uses a host-owned registry.
- `opff/dally_export.py` deletes prior account, transaction, category, and rule
  files before rebuilding them. It is a bootstrap projection, not a native
  source-of-truth writer.
- The private Dally implementation upserts current provider state in SQLite.
  The private Tally implementation reads those rows and upserts categorization
  judgments into the same database. OPFF is downstream of both today.
- The live canary can be structurally readable while failing strict freshness.
  Readability therefore cannot be treated as operating health.

The current draft also contains a model contradiction: import facts and Tally
judgments share transaction documents, but the rebuttal asks for path-class
ACLs. A path ACL cannot prevent a judgment writer from altering `source.*` in a
mixed document. The record classes must be separated or protected by a
field-diff validator. vNext separates them.

## Pack layout

Only `index.md` and `changes/` are universally required. Other folders appear
when the corresponding knowledge exists.

```text
personal-finance.opff/
  index.md

  identity/
    people/
    households/
    legal_entities/
    ownership_interests/
    beneficiary_designations/

  counterparties/
    vendors/
    vendor_accounts/
    products/

  resources/
    accounts/
    assets/
    liabilities/
    balances/
    valuations/
    positions/
    tax_lots/

  cash_flow/
    transactions/
    transfers/
    income_streams/
    recurring_flows/

  obligations/
    agreements/
    obligations/
    invoices/
    entitlements/
    insurance_policies/
    tax_positions/

  judgment/
    transaction_judgments/
    attributions/
    rules/

  management/
    budgets/
    forecasts/
    scenarios/
    decisions/
    outcomes/
    todos/
    interviews/
    interview_turns/

  provenance/
    sources/
    source_connections/
    external_records/
    collection_receipts/
    evidence/

  lifecycle_events/
  changes/

  projections/             # derived and disposable
```

This remains one centralized pack. The folders are an index and ACL boundary,
not a service boundary.

## Common record envelope

Every canonical Markdown record has one common envelope in frontmatter:

```yaml
okf_version: "0.2"
opff_version: "NEXT"
profile: opff
kind: transaction
opff_id: opff:home:transaction:provider-id
revision: 01J...
record_class: source
recorded_at: 2026-08-10T18:00:00Z
recorded_by: job:dally
supersedes: opff:home:transaction:provider-id@01H... # optional
verified:
  by: job:dally
  at: 2026-08-10T18:00:00Z
  method: plaid-transactions-sync
```

The identity rules are:

- `opff_id` is the stable logical object identity.
- `revision` identifies one immutable representation of that object.
- The immutable revision reference is `<opff_id>@<revision>`.
- `supersedes` points to the immediate prior revision, never only the bare id.
- A logical object has one root and one active tip unless a conflict is recorded.
- Forked revision tips are blocking conflicts, not last-write-wins choices.
- References to a bare `opff_id` resolve to the unique active tip.
- Evidence and provenance references should pin an exact revision.

The validator must reject cycles, missing predecessors, cross-kind
supersession, duplicate revision ids, and more than one unconflicted active tip.
Old revisions remain valid historical records. Freshness and operational gates
apply to active tips, not to superseded observations.

## Shared value semantics

The wholesale upgrade also needs common financial primitives. Without them,
every kind will invent subtly incompatible money and time rules.

- Money uses an exact decimal string plus ISO 4217 currency, for example
  `{value: "86.42", currency: USD}`. Binary floating-point is not canonical.
- Quantities, ownership percentages, interest rates, and security units also use
  exact decimal strings with an explicit unit or scale.
- A conversion between currencies requires a pinned exchange-rate observation;
  values in different currencies never sum implicitly.
- `effective_at` states when a fact applies. `observed_at` states when it was
  seen. `recorded_at` states when it entered OPFF. These are not interchangeable.
- Provider ids are opaque strings. No writer normalizes or regenerates them.
- Evidence attachments are addressed by SHA-256 and media type. Credentials,
  authentication cookies, full account numbers, and private keys remain outside
  the pack.
- Sensitive records declare `sensitivity`; the transport may encrypt the pack,
  but encryption does not change canonical identities or hashes.
- References use bare logical ids for current relationships and pinned revision
  refs when the exact historical assertion matters.

## Record classes

### Source records

Source records describe what an import rail, document, portal, or human
observation reported. Dally may propose these. Tally commits them after
validation.

Minimum source kinds are:

- `person`, `household`, and `legal_entity` for ownership and responsibility.
- `ownership_interest` and `beneficiary_designation` for who economically owns
  or receives an account, asset, entity, policy, or entitlement.
- `vendor` for a commercial counterparty. A vendor may reference a legal entity,
  but the two are never treated as the same concept.
- `vendor_account` for the household's customer relationship with a vendor.
- `product` for what is bought or entitled.
- `account`, `asset`, and `liability` for financial containers, property, and
  debts; `balance` and `valuation` capture point-in-time observations.
- `position` and `tax_lot` for investment ownership and cost basis.
- `transaction` for an imported financial event and immutable provider identity.
- `income_stream` and `recurring_flow` for expected inflows and outflows.
- `agreement`, `obligation`, `invoice`, and `entitlement` for why money is owed
  and what continued benefit exists.
- `insurance_policy` and `tax_position` for coverage, premiums, claims, filing
  periods, liabilities, payments, and evidence without attempting to file taxes.
- `source` and `source_connection` for provider identity, covered products,
  freshness, and credential-plane locators without credential values.
- `external_record` for immutable snapshots imported from another workflow.

Provider modification creates a new source revision with the same `opff_id`,
the same immutable provider identity, and `supersedes` pointing at the prior
revision. It does not rewrite the prior bytes.

### Judgment records

Judgment never edits a source record. Tally owns these kinds:

- `transaction_judgment` for review status, category, confidence, and rationale.
- `attribution` for links among a transaction, vendor account, product,
  agreement, invoice, and evidence.
- `journal_entry` for balanced postings derived from one or more source records.
- `rule` for versioned categorization or review behavior.

A new categorization appends a new `transaction_judgment` revision. The source
transaction remains byte-for-byte unchanged. This makes the import-versus-
judgment boundary mechanically enforceable instead of aspirational.

### Management and durable human knowledge

These records preserve how the person thinks and what remains to be managed:

- `decision` and `outcome`
- `todo`
- `interview` and append-only `interview_turn`
- `budget`, `forecast`, and `scenario` for numeric plans and alternatives; their
  goals or policy constraints remain pinned EMF references rather than duplicated
  OPFF policy.

An interview answer is durable evidence. Agents must search valid prior answers
before asking again, surface conflicts, and request reconfirmation only when the
answer is stale or its scope does not cover the new question.

### Operational records

Operational records make the pack safe to inherit:

- `collection_receipt`
- `lifecycle_event`
- change receipts under `changes/`
- validation receipts referenced by the face and change receipts

They are canonical history, not optional logs.

## No-delete and lifecycle semantics

There is no canonical filesystem delete operation.

- Correct content by appending a revision with `supersedes`.
- Mark an object inactive by adding a `lifecycle_event` with action `removed`.
- Void an invalid assertion with action `voided`.
- Merge duplicates with action `merged` and a surviving `opff_id`.
- Restore a previously removed object with action `restored`.
- Reverse a judgment by adding a new judgment revision.

Lifecycle state is folded in committed change-chain order. An event must name
the logical object and the exact active revision it expects; a stale target is a
conflict. Appending a content revision does not implicitly restore a removed
object. Restoration requires its own explicit event.

Example:

```yaml
kind: lifecycle_event
opff_id: opff:home:lifecycle:remove-agreement-123
revision: 01J...
record_class: operation
subject: opff:home:agreement:123
expected_revision: opff:home:agreement:123@01H...
action: removed
reason: "Agreement ended; retain history and payments."
recorded_at: 2026-08-10T18:00:00Z
recorded_by: human:daniel
evidence:
  - opff:home:external-record:cancellation-confirmation@01J...
```

Derived files, uncommitted staging files, and rebuildable projections may be
deleted. Canonical records and committed change receipts may not.

A snapshot validator cannot detect that a file disappeared unless the pack
also remembers its prior inventory. Therefore no-delete requires the change
chain below; prose and git history are insufficient.

## Change chain and concurrency

### Change receipt

Every canonical addition is committed by one content-addressed receipt in
`changes/`. The genesis receipt inventories every canonical path and its exact
SHA-256. Later receipts contain:

```yaml
change_version: 1
previous_change: <full sha256 of prior receipt, or null for genesis>
actor: job:dally
writer_role: import
recorded_at: 2026-08-10T18:00:00Z
purpose: "Append provider observations"
adds:
  - path: cash_flow/transactions/example.md
    sha256: <sha256>
    ref: opff:home:transaction:example@01J...
checks:
  protocol_strict: passed
  pack_checks: passed
```

The receipt filename is the SHA-256 of its exact UTF-8 bytes. A receipt does
not list itself. Its `previous_change` forms the chain, and its `adds` extend
the immutable inventory.

The validator must reject:

- a missing or changed inventoried file
- an unreceipted canonical file
- a receipt whose filename does not match its bytes
- a broken chain, cycle, or multiple tips
- an addition whose path already exists
- a symlink anywhere in canonical inventory

The chain proves internal consistency, but it cannot prove its own recency. If
an entire valid suffix of receipts and the files introduced by that suffix are
removed together, the remaining prefix is still internally valid. No
self-contained append-only format can distinguish that rollback from an older
legitimate snapshot.

Tally therefore stores the last accepted tip in a host-owned anti-rollback
anchor outside the pack. A transfer includes a detached envelope containing the
expected pack id and tip, signed by a separately held host or human key. On a
new host, missing or mismatched anchor evidence yields `history_recency: unknown`
and blocks canonical writes. The private signing key never enters OPFF.

Git is optional transport and human audit. It is not semantic authority.
`supersedes` defines object meaning. The change chain defines committed pack
membership, actor, and order.

### One writer

Tally is the sole physical writer of canonical pack files. This does not mean
Tally invents source facts. It means all actors use the same commit boundary:

- Dally submits import change sets.
- Tally's judgment modules submit judgment change sets.
- Human UI actions submit human change sets.
- Other agents are suggest-only and submit proposals.

The minimum commit algorithm is:

1. Acquire one host-owned exclusive lock next to the pack.
2. Resolve and verify the unique current receipt-chain tip and host anchor.
3. Compare the tip with the caller's `expected_head`; reject stale callers.
4. Enforce writer-role, path, kind, and immutable-field ACLs.
5. Strictly validate the prospective committed view.
6. Write new files with no-clobber semantics and fsync them.
7. Write and fsync the content-addressed change receipt last.
8. Release the lock and rebuild or increment the projection.

Readers consider only files reachable through the committed inventory. A crash
before the receipt leaves an uncommitted orphan, not a visible partial commit.
Startup quarantines such files and records the recovery; it never silently
promotes them. A stale `expected_head` creates a conflict receipt or a rejected
proposal, never an overwrite.

This is deliberately a single-host, single-writer design. A CRDT and distributed
lock are WONTFIX until measured multi-host write demand exists.

## Writer ACL

| Writer role | May propose | May commit | Forbidden |
|-------------|-------------|------------|-----------|
| Dally import | source revisions, collection receipts | through Tally commit path | judgment, policy, physical delete |
| Tally judgment | judgments, journal entries, rules, management revisions | through Tally commit path | changing source revisions |
| Human | any valid source, judgment, management, or lifecycle addition | through Tally commit path with provenance | physical delete, rewriting committed bytes |
| Collector agent | source proposals and collection receipts | never directly | canonical filesystem writes, effects |
| Reader agent | queries and patch proposals | never directly | all canonical writes |

Path ACLs alone are insufficient. Validation also checks `record_class`, kind,
supersession lineage, and immutable provider fields. Credential pointers are
allowed; credentials and secrets are not.

## AI collection completeness

An AI coordinator must declare collection scope before delegating. Each expected
surface receives exactly one terminal result in a `collection_receipt`:

```yaml
kind: collection_receipt
opff_id: opff:home:collection:2026-08-10-subscriptions
revision: 01J...
record_class: operation
collector: agent:collector-1
scope: "Active recurring software obligations"
started_at: 2026-08-10T17:00:00Z
finished_at: 2026-08-10T17:15:00Z
surfaces:
  - id: plaid-transactions
    source: opff:home:source-connection:plaid
    window: "2026-05-01/2026-08-10"
    status: complete
    observed_count: 42
    produced:
      - opff:home:transaction:example@01J...
    limitations: []
  - id: vendor-portals
    status: partial
    observed_count: 2
    limitations:
      - "One portal required human login."
overall_status: partial
```

Allowed surface statuses are `complete`, `partial`, `unknown`, and `failed`.
`overall_status` is derived, not chosen: it is `complete` only when every
declared surface is complete. Missing receipts, omitted expected surfaces,
unbounded negative claims, and worker silence cannot produce a green result.

A collector may add newly discovered surfaces, but may not silently narrow the
declared scope. Partial, unknown, and failed surfaces create or reference an
OPFF TODO. This reuses one receipt kind instead of adding a collection service.
"Rally" may remain an internal Tally workflow name; it is not a third daemon.

## Agent boot contract

`OPFF_AGENT.md` declares logical host query and check ids, never executable
paths or pack-supplied argv. A transferable pack must expose this bounded boot
set:

1. Face document, current change-chain tip, and anti-rollback anchor status.
2. Last strict protocol and pack-check receipts.
3. Active people, household, and legal-entity ownership map.
4. Active agreements, obligations, entitlements, and renewal dates.
5. Open reviews, TODOs, pending decisions, and unresolved conflicts.
6. Active rules and policy pins.
7. Stale source connections, balances, and incomplete collection surfaces.
8. Recent changes since the prior handoff.

These may be bounded host queries over a rebuildable projection. The query
results do not become authority and the whole pack need not enter model context.

## Engine boundary

The default command model is declared host commands only. Pack-borne code is
never auto-executed.

The current `opff-engine` removes pack-controlled executable selection, but its
`read_only` value is a label, not an operating-system sandbox. A registered
command still runs with the user's filesystem and network permissions. The
registry also needs an executable content or package-version pin before it can
claim a pinned command.

Therefore:

- Trusted built-in Tally and validator commands may run through the host registry.
- Pack checks run only after protocol validation and default offline.
- Every host command has a timeout, bounded stdout/stderr, a sanitized
  environment, and a pinned executable or installed-package digest.
- A command with network or write authority must declare that authority and pass
  the relevant human or EMF gate.
- Untrusted code is WONTFIX for vNext. If later required, it runs in a short-lived
  external sandbox with a read-only pack mount, no credentials, no network by
  default, bounded output, and an empty writable scratch directory.

The engine is a library/CLI boundary, not a third always-on process.

## Tally-native operating model

At startup Tally must:

1. Validate the receipt chain and canonical inventory.
2. Run protocol validation before private checks.
3. Refuse operating mode when blocking freshness or conflicts exist.
4. Build its SQLite/search projection solely from committed OPFF records.
5. Expose the bounded boot queries.

For every mutation Tally accepts a typed change set with `expected_head`, actor,
writer role, purpose, and proposed immutable records. It returns either a
committed change receipt or a structured refusal. It never edits an existing
canonical file.

Dally retains credentials, provider cursors, and temporary staging state. Once
a Dally observation is committed, OPFF is authoritative for the imported fact.
Dally's database remains an import cache and may be rebuilt or reconnected
without erasing committed OPFF history.

## Migration and proof sequence

1. Freeze the current v0.2 branch as a model prototype; do not relabel it as
   native operation.
2. Implement the common envelope, revision graph, lifecycle event, change chain,
   and collection receipt in the validator using anonymized fixtures.
3. Create a genesis change receipt for a copy of the private canary pack. Never
   run the destructive exporter against that native pack afterward.
4. Build a Tally read-only projection from the pack and compare stable ids,
   balances, transaction totals, judgments, rules, and open work with current
   stores.
5. Shadow-read both systems until every unexplained difference is classified.
6. Enable one low-risk Tally judgment append through the canonical commit path.
7. Enable Dally import proposals and prove replay idempotency plus provider
   modification/removal revisions.
8. Rebuild Tally's projection from an empty database and prove equivalent
   operational outputs.
9. Declare OPFF the source of truth only after rollback, crash recovery, strict
   validation, and projection-rebuild canaries pass.

No daemon restart, money movement, cancellation, vendor contact, or public use
of private ledger data belongs in this design pass.

## Required canaries

- Physically delete an inventoried fixture file: validation must fail.
- Modify committed fixture bytes: validation must fail.
- Remove the newest valid receipt suffix: validation against the host or
  transfer anchor must report rollback instead of accepting the older tip.
- Add a `removed` lifecycle event: the target disappears from active views but
  remains in canonical history.
- Submit two changes against one head: exactly one commits; the other conflicts.
- Crash after staging additions but before the receipt: readers see no partial
  commit and recovery quarantines the orphan.
- Replay one provider transaction: no duplicate logical object is created.
- Receive a provider modification: a new source revision appears and prior bytes
  remain unchanged.
- Attempt a Tally edit to `source.*`: ACL validation refuses it.
- Omit one delegated collection surface: overall status cannot be complete.
- Mark a surface unknown: the result remains explicit and non-green.
- Make protocol validation fail: no pack check or mutating command runs.
- Rebuild an empty projection: active objects and financial aggregates match.

## Critical review of the rebuttal

The rebuttal is correct that security, ACLs, concurrency, history roles, a boot
set, Tally ownership, and validation order block mutating implementation. It is
not sufficient in four places:

1. Path ACLs do not protect mixed source/judgment documents. Record-class and
   immutable-field validation are also required.
2. A host allowlist prevents pack-selected RCE but does not make a host command
   read-only. Trust and sandbox claims must remain separate.
3. "No delete" cannot be enforced from a standalone snapshot. An immutable
   inventory/change chain detects interior loss, and an external expected-head
   anchor is still required to detect valid-prefix rollback.
4. Requiring shared OKF agent machinery now is premature. OPFF should prove the
   contract in a private finance canary, then extract the generic subset. The
   accepted failure mode is temporary duplication in design notes, not divergent
   executable runtimes.

The rebuttal is also too loose when it suggests one judgment writer. Humans must
remain semantic authors, while one Tally commit path serializes physical writes.
Those are different roles.

## Critical review of the proposal

The revised proposal correctly rejects pack-borne code by default, but remains
an incomplete roadmap:

- `OPFF_AGENT.md` currently declares commands but not boot queries, writer roles,
  current head, or blocking gates.
- The engine's read-only classification is not mechanically enforced.
- Executable pinning is not implemented.
- Mutating commands have no ACL or concurrency contract.
- The proposal does not resolve git versus supersession versus receipts.
- It does not solve context bounds, collection completeness, or no-delete proof.
- The current Dally exporter directly contradicts native append-only operation.

Answers to the rebuttal's demands are therefore:

| Demand | vNext answer |
|--------|--------------|
| Execution model | Host-declared trusted commands only; untrusted code WONTFIX |
| Write ACL | One Tally commit path plus role, path, kind, and immutable-field ACLs |
| Concurrency | Host lock plus receipt-head compare-and-swap |
| History | Supersession is semantic; change chain is commit authority; git optional |
| Boot set | Eight bounded surfaces listed above |
| OKF-wide | WONTFIX until the OPFF private canary proves reuse |
| Tally writer | Sole physical writer; humans and Dally remain typed semantic authors |
| Validation | Receipt/inventory, then protocol strict, then offline pack checks |

## BLOCKING

- Common revision identity, active-tip resolution, and generic lifecycle events.
- Genesis inventory and content-addressed change-chain validation.
- Host-owned and detached-transfer expected-head anchors for rollback detection.
- Tally's one-writer `expected_head` commit boundary and complete ACL matrix.
- Separation of transaction source records from Tally judgment records.
- Collection-receipt validation that cannot false-green omitted work.
- Projection rebuild parity and current-pack freshness gates.
- Honest engine trust language plus executable pinning before broader auto-run.

## NON-BLOCKING

- A shared OKF-wide agent-face specification.
- Distributed multi-host writes or CRDTs.
- Pack-borne untrusted code support.
- Git as a required transport.
- New UI work beyond the commit and boot-query boundaries.

## Smallest next artifact

This file is the smallest design artifact; do not rewrite `SPEC.md` from it yet.

Implementation proofs on this branch (still incomplete vNext):

1. `opff/change_chain.py`, `examples/vnext-change-chain/`, `tests/test_change_chain.py`
   — committed inventory, no rewrite/delete, detached expected-head anti-rollback.
2. `opff/revision.py`, `examples/vnext-revision-lifecycle/`, `tests/test_revision.py`
   — common envelope, revision graph (one root/tip), additive lifecycle fold in
   change-chain order, active projection after `removed`.
3. `DESIGN-opff-vnext-core-contract.md`, `opff/revision.py`, and
   `tests/test_core_contract.py` — opt-in core record fields, path/class/writer
   ACLs, source/judgment separation, exact money, coverage completeness,
   collection receipts, balanced journal entries, provider-source immutability,
   and additive provider removal.
4. `opff/transfer.py` and `tests/test_core_contract.py` — detached JSON envelope,
   canonical signing payload, expected-head and complete-file manifest checks,
   expiration, and an explicit blocking result while Ed25519 remains unverified.
5. `opff/commit.py` and `tests/test_core_contract.py` — one host lock,
   expected-head compare-and-swap, prospective full-pack validation, no-clobber
   additions, receipt-last commit, fsync, external anchor advance, and recovery
   on either side of receipt creation.
6. `opff/projection.py` and `tests/test_core_contract.py` — deterministic active
   projection plus bounded pack, identity, obligation, open-work, rule, source,
   and recent-change boot views.

Not yet implemented: Tally's private adapter to the generic commit/projection
APIs, host Ed25519 key verification, private legacy-store parity, full vNext
kind coverage, private-pack migration, or SPEC promotion. The implemented ACL
applies only to packs that explicitly declare `opff-vnext-core-1`.
