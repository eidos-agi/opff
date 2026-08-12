# OPFF vNext core record contract

**Status:** normative design and private-canary contract. Not OPFF SPEC.

**Contract id:** `opff-vnext-core-1`

## Purpose

This is the smallest authority-bearing slice needed to test OPFF as a
transferable personal-finance source of truth. It turns the external-model
survey into exact record, writer, reference, and transfer rules without
promoting unfinished work into `SPEC.md`.

A pack opts into this contract from its household face:

```yaml
contracts:
  - opff-vnext-core-1
canonical_writer: job:tally
```

The contract is additive. Packs that do not declare it remain partial vNext or
v0.x packs and must not be described as passing this contract.

## Common envelope

Every committed record under this contract MUST contain:

```yaml
okf_version: "0.2"
opff_version: "NEXT"
profile: opff
kind: person
opff_id: opff:example:person:owner
revision: 01JEXAMPLE0000000000000001
record_class: source
recorded_at: 2026-08-10T18:00:00Z
recorded_by: human:example
title: "Example Person"
```

`supersedes`, when present, MUST pin the immediate predecessor as
`<opff_id>@<revision>`. A record's kind and record class cannot change across
revisions.

Common scalar rules:

- Actors begin with `human:`, `job:`, or `agent:`.
- Dates and timestamps use ISO 8601. Timestamps include a timezone.
- Money is `{value: "25.00", currency: USD}`. The value is a quoted exact
  decimal string; binary floating point is not canonical.
- Percentages and confidence values are also quoted exact decimal strings.
- Bare OPFF ids mean the current active object. Evidence and observations that
  justify a claim pin an exact revision.
- Credential locators may appear. Passwords, tokens, cookies, private keys,
  provider cursors with bearer authority, and full account numbers may not.

## Writer and path contract

Each change receipt records both semantic authorship and the physical committer:

```yaml
actor: job:dally
writer_role: import
committed_by: job:tally
```

`committed_by` MUST equal the household face's `canonical_writer`. The receipt
`actor` MUST equal each added record's `recorded_by`; a mixed-author batch uses
separate receipts.

| Writer role | Allowed record classes | Additional constraint |
|---|---|---|
| `import` | `source`; bounded `operation` | Lifecycle events may remove only source records and must use `cause: source_removed` |
| `judgment` | `judgment`, `management` | Cannot add or supersede source records |
| `human` | all | Still cannot rewrite or physically delete committed bytes |

Collector and reader agents submit proposals. They do not become a fourth
canonical writer role.

| Kind | Class | Canonical path |
|---|---|---|
| `household` | `source` | `index.md` |
| `person` | `source` | `identity/people/` |
| `address` | `source` | `identity/addresses/` |
| `legal_entity` | `source` | `identity/legal_entities/` |
| `ownership_interest` | `source` | `identity/ownership_interests/` |
| `source_connection` | `source` | `provenance/source_connections/` |
| `collection_receipt` | `operation` | `provenance/collection_receipts/` |
| `external_record` | `source` | `provenance/external_records/` |
| `account` | `source` | `resources/accounts/` |
| `transaction_observation` | `source` | `cash_flow/transactions/` |
| `vendor` | `source` | `counterparties/vendors/` |
| `vendor_account` | `source` | `counterparties/vendor_accounts/` |
| `product` | `source` | `counterparties/products/` |
| `transaction_judgment` | `judgment` | `judgment/transaction_judgments/` |
| `journal_entry` | `judgment` | `judgment/journal_entries/` |
| `agreement` | `source` | `obligations/agreements/` |
| `obligation` | `source` | `obligations/obligations/` |
| `invoice` | `source` | `obligations/invoices/` |
| `entitlement` | `source` | `obligations/entitlements/` |
| `decision` | `management` | `management/decisions/` |
| `todo` | `management` | `management/todos/` |
| `interview` | `management` | `management/interviews/` |
| `interview_turn` | `management` | `management/interview_turns/` |
| `interview_response` | `management` | `management/interview_responses/` |
| `lifecycle_event` | `operation` | `lifecycle_events/` |

Folders remain one pack. They are lookup and write-authority boundaries, not
services.

## Core records

### `household`

The pack face identifies the managed personal unit.

| Field | Requirement |
|---|---|
| `status` | MUST be `bootstrap`, `importing`, `reconciling`, `operating`, or `archived` |
| `members` | MUST be a non-empty list of `person` ids |
| `contracts` | MUST include `opff-vnext-core-1` |
| `canonical_writer` | MUST be an actor id |

### `person`

`person` is a human actor. It is not a vendor and does not need a shell legal
entity merely to own a personal account.

| Field | Requirement |
|---|---|
| `name` | MUST be a map with `display`; `given`, `middle`, `family`, and `suffix` are optional |
| `status` | MUST be `active`, `inactive`, or `deceased` |
| `addresses` | MAY list current or historical `address` ids |

### `address`

An address is separate because a residence, mailing address, registered office,
or headquarters can have a different subject, sensitivity, and effective
period.

| Field | Requirement |
|---|---|
| `address_kind` | MUST be `residence`, `mailing`, `registered`, `headquarters`, `service`, or `other` |
| `subjects` | MUST be a non-empty list of `person`, `household`, or `legal_entity` ids |
| `lines` | MUST be a non-empty list of address lines |
| `locality`, `region`, `postal_code` | MUST be non-empty strings |
| `country` | MUST be an ISO 3166-1 alpha-2 code |
| `valid_from` | MUST be an ISO date |
| `valid_to` | MAY be an ISO date not before `valid_from` |
| `sensitivity` | MUST be `personal` or `restricted` |

This follows vCard's structured-address idea without requiring RDF.

### `legal_entity`

A juridical organization, trust, or registered business. A vendor may point to
one, but the records do not merge.

| Field | Requirement |
|---|---|
| `registered_name` | MUST be the official or best-known legal name |
| `legal_form` | MUST be `llc`, `corporation`, `partnership`, `trust`, `nonprofit`, `sole_proprietorship`, or `other` |
| `status` | MUST be `proposed`, `active`, `inactive`, or `dissolved` |
| `jurisdiction` | MAY contain `country` and `region` |
| `registration` | MAY contain `authority`, `identifier`, and `scheme` |
| `formed_at` | MAY be an ISO date |
| `registered_address`, `headquarters_address` | MAY reference separate `address` records |

This is a small GLEIF/FIBO mapping; an LEI is optional evidence, not a
requirement.

### `ownership_interest`

Ownership, control, signing authority, and beneficiary status are different
relationships. This kind models ownership only; other relationship kinds can be
added after the private canary proves a need.

| Field | Requirement |
|---|---|
| `owner` | MUST reference a `person`, `household`, or `legal_entity` |
| `owned` | MUST reference the owned OPFF object |
| `interest_kind` | MUST be `direct`, `indirect`, `beneficial`, `economic`, or `legal` |
| `percentage` | MAY be an exact decimal from `0` through `100` |
| `effective_from` | MUST be an ISO date |
| `effective_to` | MAY be an ISO date not before `effective_from` |
| `evidence` | MUST contain at least one pinned record reference |

### `source_connection`

This records permission and observed collection coverage, not credentials or a
claim that a provider is complete forever.

| Field | Requirement |
|---|---|
| `provider` | MUST be a non-empty provider slug |
| `status` | MUST be `active`, `stale`, `requires_user`, or `closed` |
| `products` | MUST be a non-empty list of source resource names |
| `credential_locator` | MUST be a non-secret credential-plane locator |
| `consent` | MUST contain `status` and `permissions`; dates are optional |
| `coverage` | MUST contain one entry for every declared product |
| `last_collected_at`, `stale_after` | MUST be ISO timestamps |
| `sync_state_locator` | MAY point to host-owned cursor state; the cursor value stays out of the pack |

Consent status is `granted`, `expired`, `revoked`, `not_required`, or `unknown`.
Migration and read-only discovery use `unknown` rather than inventing consent. Every
coverage entry has `resource`, `requested_from`, `observed_from`,
`requested_through`, `observed_through`, `status`, and `limitations`. Status is
`complete`, `partial`, `unknown`, or `failed`. A missing product or unbounded
window cannot be `complete`.

### `collection_receipt`

A bounded collection run declares every expected surface and records one
terminal result per surface.

| Field | Requirement |
|---|---|
| `collector` | MUST be an actor id |
| `scope` | MUST state the bounded collection question |
| `started_at`, `finished_at` | MUST be ISO timestamps in order |
| `surfaces` | MUST be a non-empty list of terminal surface results |
| `overall_status` | MUST equal the status derived from all surfaces |

Each surface has `id`, optional `source_connection`, `status`, non-negative
`observed_count`, `produced` pinned refs, and `limitations`. Overall status is
`failed` if any surface failed, otherwise `unknown` if any is unknown,
otherwise `partial` if any is partial, and `complete` only when all are
complete.

### `external_record`

An external record is an immutable source snapshot. It can preserve a source
document losslessly during migration without pretending the document has
already been normalized.

| Field | Requirement |
|---|---|
| `source_system` | MUST be a lowercase provider or system slug |
| `external_id`, `record_type`, `source_status` | MUST identify the source object and captured state |
| `captured_at` | MUST be an ISO date or timestamp |
| `source_updated_at` | MAY be an ISO date or timestamp |
| `source_url` | MAY be an HTTPS URL |
| `snapshot_sha256` | MUST hash the exact Markdown body |
| `subjects` | MAY reference objects described by the snapshot |
| `content_encoding` | MAY be `base64` for a lossless embedded UTF-8 source document |
| `source_path`, `source_sha256` | MUST accompany `base64` and identify/hash the decoded source bytes |

Encoded source documents remain subject to the no-secrets rule. Decoding,
hash verification, UTF-8 validation, and secret scanning occur before the
record can pass.

### `account`

| Field | Requirement |
|---|---|
| `account_class` | MUST be `asset`, `liability`, `equity`, `income`, or `expense` |
| `status` | MUST be `open`, `closed`, or `unknown` |
| `owner` | MUST reference a `person`, `household`, or `legal_entity` |
| `currency` | MUST be an ISO 4217 code |
| `source_connection` | MAY reference the importing connection |
| `source` | MAY contain immutable provider and account ids |
| `mask` | MAY contain no more than four non-secret trailing characters |

### `transaction_observation`

This record preserves what an import rail reported. It cannot contain category,
review, normalized vendor, attribution, or journal postings.

| Field | Requirement |
|---|---|
| `account` | MUST reference the affected account |
| `source_connection` | MUST reference the source connection |
| `source` | MUST contain `provider` and immutable `transaction_id`; `account_id` and `item_id` are optional |
| `state` | MUST be `pending`, `posted`, or `reversed` |
| `effective_at`, `observed_at` | MUST be ISO dates or timestamps |
| `amount` | MUST be exact money |
| `description_raw` | MUST preserve the source descriptor |
| `description_fidelity` | MAY be `source_raw` or `legacy_normalized`; migration MUST disclose degraded fidelity |
| `pending_observation` | MAY pin the pending observation replaced by a posted observation |
| `reverses` | MAY pin the observation reversed by this one |

A revision of one observation MUST retain provider, transaction id, and source
connection. Provider account/security id lineage is represented explicitly,
not assumed permanent.

### `vendor`

| Field | Requirement |
|---|---|
| `canonical_name` | MUST be the normalized commercial name |
| `status` | MUST be `observed`, `active`, or `inactive` |
| `aliases` | MAY contain raw descriptors and display aliases |
| `legal_entity` | MAY reference the juridical entity behind the vendor |

A vendor merge is a `lifecycle_event`; it is not a status rewrite.

### `vendor_account`

| Field | Requirement |
|---|---|
| `vendor` | MUST reference the vendor relationship |
| `owner` | MUST reference the person or legal entity holding the account |
| `status` | MUST be `observed`, `active`, or `closed` |
| `account_locator` | MUST be a non-secret vendor-side locator |
| `evidence` | MUST contain pinned source evidence |

### `product`

| Field | Requirement |
|---|---|
| `vendor` | MUST reference the supplying vendor |
| `name` | MUST identify the purchased or entitled product |
| `status` | MUST be `observed`, `active`, `inactive`, or `discontinued` |
| `billing_model` | MUST be `recurring`, `usage`, `one_time`, `hybrid`, or `other` |
| `evidence` | MUST contain pinned source evidence |

### `transaction_judgment`

| Field | Requirement |
|---|---|
| `transaction` | MUST pin one `transaction_observation` revision |
| `review_status` | MUST be `unreconciled`, `needs_human`, or `reconciled` |
| `vendor`, `category`, `transfer` | MAY reference normalized judgment objects |
| `vendor_account`, `product`, `agreement`, `invoice`, `for_entity` | MAY preserve causal attribution links |
| `confidence` | MAY be an exact decimal from `0` through `1` |
| `rationale` | MUST explain the judgment |
| `decided_at`, `decided_by` | MUST identify when and by whom |
| `evidence` | MUST be a non-empty list of pinned references |

It cannot contain provider source identity, imported amount, or imported dates.
A new categorization supersedes this judgment, never the transaction.

### `journal_entry`

| Field | Requirement |
|---|---|
| `effective_at` | MUST be an ISO date or timestamp |
| `source_observations` | MUST be a non-empty list of pinned transaction observations |
| `postings` | MUST contain at least two exact-money account legs that sum to zero per currency |

The journal is a judgment derived from source observations. It cannot replace or
rewrite those observations.

### `agreement`

| Field | Requirement |
|---|---|
| `agreement_kind` | MUST be `subscription`, `membership`, `lease`, `service`, `insurance`, `loan`, `employment`, or `other` |
| `status` | MUST be `observed`, `active`, `paused`, `ended`, or `disputed` |
| `payer` | MUST reference a `person` or `legal_entity` |
| `vendor` | MUST reference a vendor |
| `started_at`, `ended_at` | MAY define the effective period |
| `expected_amount`, `interval` | MAY describe expected economics |
| `vendor_account`, `products` | MAY identify the customer relationship and covered products |
| `evidence` | MUST contain pinned source evidence |

Agreement terms remain separate from algorithms that project events, following
the useful ACTUS distinction without importing institutional contract breadth.

### `obligation`

| Field | Requirement |
|---|---|
| `agreement` | MUST reference the governing agreement |
| `obligor` | MUST reference the person or legal entity responsible |
| `obligee` | MUST reference the vendor, person, or legal entity owed performance |
| `obligation_kind` | MUST be `payment`, `renewal`, `notice`, `filing`, `service`, or `other` |
| `status` | MUST be `expected`, `due`, `satisfied`, `waived`, or `disputed` |
| `due_at` | MAY be an ISO date or timestamp |
| `amount` | MAY be exact money |
| `period` | MAY contain ISO `start` and `end` dates |
| `evidence` | MUST contain pinned evidence |

An invoice is one source observation of a demand, an expected payment is a
plan, and a transaction is an actual imported event. None overwrites another.

### `invoice`

| Field | Requirement |
|---|---|
| `status` | MUST be `observed`, `issued`, `paid`, `void`, `refunded`, or `disputed` |
| `vendor`, `vendor_account`, `payer`, `agreement` | MUST reference the commercial relationship |
| `issued_at`, `billing_period` | MUST identify issuance and bounded service period |
| `source` | MUST contain immutable provider and `invoice_id` values |
| `line_items` | MUST contain descriptions, product references, and exact money |
| `tax`, `credits`, `total` | MUST be exact money in one currency and reconcile arithmetically |
| `evidence` | MUST contain pinned source evidence |

Invoice revisions retain provider and invoice id. Vendor, payer, account,
agreement, product, and arithmetic links must remain causally consistent.

### `entitlement`

| Field | Requirement |
|---|---|
| `status` | MUST be `observed`, `active`, `suspended`, or `ended` |
| `agreement`, `vendor_account`, `product` | MUST reference the governing commercial graph |
| `beneficiary` | MUST reference the person or legal entity receiving the benefit |
| `features` | MAY list human-readable benefits |
| `evidence` | MUST contain pinned source evidence |

### `decision`

| Field | Requirement |
|---|---|
| `status` | MUST be `proposed`, `approved`, `rejected`, `executed`, or `superseded` |
| `action` | MUST be `review`, `cancel`, `renegotiate`, `consolidate`, `switch`, `dispute`, or `other` |
| `subjects` | MUST be a non-empty list of referenced objects |
| `reason` | MUST explain the decision or proposal |
| `decided_at`, `decided_by` | MAY identify a completed human or agent decision |
| `evidence` | MUST contain pinned source evidence |

Only `proposed` decisions appear as open work. Approved decisions are durable
facts; any implementation still required must be represented by an open TODO,
not inferred from approval status.

### `todo`

| Field | Requirement |
|---|---|
| `status` | MUST be `open`, `blocked`, `done`, `cancelled`, or `superseded` |
| `priority` | MUST be `high`, `medium`, or `low` |
| `reason`, `next_action` | MUST state why the work exists and the next concrete step |
| `assigned_to` | MUST be an actor id |
| `due_at` | MAY be an ISO date or timestamp |
| `subjects` | MAY reference the objects affected by the work |
| `blocked_by` | MAY reference other TODOs |
| `evidence` | MAY contain pinned source evidence |
| `external_refs` | MAY retain non-authoritative external work identifiers |

Completion, cancellation, and replacement are new revisions. They do not
delete prior work records.

### `interview`

An interview preserves the durable collection session, including unanswered
questions. A normalized answer alone is insufficient transfer evidence.

| Field | Requirement |
|---|---|
| `status` | MUST be `open`, `paused`, `completed`, or `abandoned` |
| `purpose`, `scope` | MUST state why and what is being collected |
| `respondent`, `interviewer` | MUST be actor ids |
| `consent_status` | MUST be `pending`, `granted`, or `withdrawn` |
| `reuse_policy` | MUST be `durable` or `durable_restricted` |
| `subjects` | MUST be a non-empty list of referenced objects |
| `related_records` | MAY reference related work or source records |

### `interview_turn`

| Field | Requirement |
|---|---|
| `interview` | MUST reference the owning interview |
| `sequence` | MUST be a positive integer unique within the interview |
| `turn_kind` | MUST be `question` or `answer` |
| `actor` | MUST equal the envelope's `recorded_by` actor |
| `content` | MUST retain the exact durable question or answer |
| `responds_to` | An answer MUST pin the exact question revision; a question MUST omit it |
| `valid_from`, `stale_after` | Answers MUST have `valid_from`; `stale_after` is optional |
| `targets`, `claims` | MAY retain lists of proposed fields and extracted claims |
| `sensitivity` | MUST be `personal`, `restricted`, or `credential_pointer_only` |

Questions and answers in one interview must have unique sequence values. An
answer must follow and belong to the same interview as its pinned question.

### `interview_response`

| Field | Requirement |
|---|---|
| `interview_id` | MUST be a stable non-secret session identifier |
| `question_id` | MUST be stable within that interview |
| `question_text` | MUST retain the exact question needed to interpret the answer offline |
| `subject` | MUST reference the OPFF object the answer describes |
| `respondent`, `recorder` | MUST be actor ids; they may differ |
| `status` | MUST be `in_progress`, `completed`, `amended`, `entered_in_error`, or `stopped` |
| `answered_at`, `valid_from` | MUST be ISO dates or timestamps |
| `stale_after` | MAY require later reconfirmation |
| `answer` | MUST contain `type` and a value compatible with that type |
| `sensitivity` | MUST be `personal`, `restricted`, or `credential_pointer_only` |

Answer types in this contract are `string`, `boolean`, `date`, `decimal`,
`money`, and `reference`. Amendments are new revisions with `supersedes`.
`interview_response` is an optional normalized fact; it does not replace the
durable interview and turn records when those records exist.

## Provider removal and no-delete

A provider `removed` event does not delete or rewrite a transaction. An import
receipt adds a `lifecycle_event`:

```yaml
kind: lifecycle_event
record_class: operation
subject: opff:example:transaction:pending-1
expected_revision: opff:example:transaction:pending-1@01J...
action: removed
cause: source_removed
source_connection: opff:example:source-connection:bank
reason: "Provider no longer returns this pending transaction."
```

For pending-to-posted transitions, the posted `transaction_observation` pins the
pending observation and the additive event removes the pending object from the
active projection. Both original byte sequences remain committed.

## Detached transfer envelope

The transfer envelope is JSON outside the canonical pack directory. JSON avoids
inventing YAML canonicalization for signatures.

```json
{
  "transfer_version": 1,
  "pack_id": "opff:example:household",
  "expected_head": "<sha256>",
  "created_at": "2026-08-10T18:00:00Z",
  "expires_at": "2026-08-11T18:00:00Z",
  "manifest": {
    "file_count": 12,
    "total_bytes": 12345,
    "inventory_sha256": "<sha256>"
  },
  "required_contracts": ["opff-vnext-core-1"],
  "signature": {
    "algorithm": "ed25519",
    "key_id": "host-key:example",
    "value": "<base64>"
  }
}
```

The signed payload is canonical UTF-8 JSON of the envelope with `signature`
removed, keys sorted, no insignificant whitespace, and ASCII escaping enabled.
The inventory digest is SHA-256 over sorted lines of
`<file-sha256><two spaces><canonical-path><newline>`.

The stdlib validator can prove structure, expected head, inventory digest,
counts, byte size, contract declaration, and expiration. It cannot honestly
verify Ed25519. The host engine MUST verify the signature against an authorized
public key before canonical writes; until then transfer authority is blocked,
not warning-green.

## Validation order

1. Validate the immutable change chain and detached expected head.
2. Parse common envelopes and revision graphs.
3. Enforce receipt actor, canonical committer, writer role, record class, kind,
   and path ACLs.
4. Validate core kind fields and cross-record references.
5. Fold lifecycle events in committed order.
6. Validate the detached transfer manifest and expiry.
7. Verify the detached signature in the host engine.
8. Run pack checks only after all prior gates pass.

## Deferred

- Full CEL or Rego execution.
- Distributed writers or CRDTs.
- Full GLEIF, FIBO, ISO 20022, ACTUS, or FHIR schemas.
- Tax filing and money movement.
- `SPEC.md` promotion.
- Live private-pack migration.

The contract advances only after anonymized valid and adversarial canaries pass
and Tally can rebuild a read-only projection from committed records.
