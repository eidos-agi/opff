# OPFF agent transfer contract

**Status:** design note only. Not SPEC. Not validator-enforced.

## Purpose

If OPFF is to transfer cleanly between agents, the pack must contain enough
information for a new agent to take over without tribal knowledge, silent data
loss, or unsafe writes.

Transferability means a new agent can answer, from the pack and approved host
tools alone:

1. What is true?
2. What may I change?
3. What must I check first?
4. How do I record change without destroying history?

## Core rule: no delete

OPFF should not use physical delete as a format primitive.

- Facts are append-only once written.
- A removal is represented by an additive record, not by erasing the prior one.
- A correction is represented by supersession, voiding, or merge records with
  explicit provenance.
- Derived projections may be rebuilt or discarded; canonical documents may not
  silently disappear.

If a writer unlinks prior canonical documents or rebuilds a pack by wipe and
rewrite, that writer is not operating in a transfer-safe mode.

## Minimum transfer surfaces

An agent-transferable pack should declare at least the following surfaces.

### 1. Authority surface

The pack must say:

- canonical truth lives in pack documents
- projections are derived only
- evidence does not outrank documents by itself
- checks do not outrank protocol validity
- external policy/research pins constrain decisions but do not rewrite facts

### 2. Writer roles

The pack must distinguish:

- import writers: may append import-class facts
- judgment writers: may add judgment records, promote rules, and reconcile
- human writers: may perform any allowed canonical mutation with provenance
- non-writer agents: may inspect, validate, and propose patches only

Default recommendation:

- one automated import writer
- one default automated judgment writer
- humans remain allowed writers
- all other agents default to suggest-only

### 3. Path-class ACLs

Each canonical path class needs explicit write rules.

Minimum classes:

- `accounts/`
- `transactions/`
- `categories/`
- `rules/`
- `recurring/`
- `evidence/`
- `changes/`
- `projections/`

Minimum rule shape per class:

- who may add
- who may supersede
- who may mark removed/voided/merged
- whether physical delete is forbidden
- whether the class is canonical or derived

### 4. Boot working set

A new agent should not need to read the entire financial life first.

The pack should define a minimum boot set:

- household face
- current validation status
- open review queue
- active rules
- freshness/staleness summary
- unresolved conflicts
- pending human decisions
- recent changes since last handoff

This can be declared as canonical file paths, bounded queries, or both.

### 5. Validation contract

The pack should define:

- required validation order
- which checks are blocking
- which checks are advisory
- which checks must be offline
- what freshness conditions block judgment actions

Default rule:

1. protocol validate first
2. pack checks second
3. human/policy gate before effectful judgment changes

### 6. Command contract

If host tools are used, the pack should declare:

- exact allowlisted command name
- allowed arguments or subcommands
- read-only vs mutating classification
- required environment assumptions
- whether human opt-in is required

Default transfer-safe posture:

- host-installed allowlisted commands only
- no default execution of in-pack arbitrary scripts
- no network-required check unless explicitly marked and human-approved

### 7. Change model

The pack should define additive change primitives for canonical history.

Minimum cases:

- supersede a prior document
- void a mistaken import
- merge duplicates
- mark removed from active use
- promote a rule
- reverse a judgment decision

Each change record should identify:

- target object id
- change type
- actor
- timestamp
- reason
- evidence refs
- prior revision or object id

### 8. Concurrency model

Transfer fails if two writers can silently stomp each other.

The pack should name one concrete model. Minimum viable model:

- import writes are append-only
- canonical object ids are stable
- one automated judgment writer holds the write lease at a time
- concurrent human edits require revalidation before judgment commit
- conflicts are recorded, not silently last-write-wins

### 9. Identity and revision anchors

Every canonical object needs:

- stable object id
- revision anchor or equivalent change lineage
- explicit supersedes/voids/merges links when history changes meaning

Without stable anchors, an incoming agent cannot tell whether two files are two
objects or two revisions of one object.

### 10. Policy and secret boundaries

The pack should expose:

- policy pins that constrain allowed actions
- secret locators, never secret values
- the exact point where pack authority stops and credential authority begins

### 11. Handoff state

A transfer-safe pack should expose current operational state, not just data.

Minimum handoff state:

- open review items
- blocked checks
- stale accounts/imports
- pending approvals
- active write lease holder
- last successful validation receipt

## What this implies for Tally-native OPFF

If Tally is to read and write OPFF as first-class source of truth:

- Tally cannot rely on wipe-and-rebuild semantics for canonical paths.
- Tally must emit additive canonical changes.
- Tally must respect path-class ACLs.
- Tally must record judgment provenance.
- Tally must fail closed on stale or invalid packs.

This is stricter than “export to OPFF.” It is the minimum needed for OPFF to be
handed from one agent or tool to another without hidden state.

## Smallest viable next step

Before any executable-pack machinery, define two tiny conventions:

1. `OPFF_AGENT.md` as the boot and command contract
2. `changes/` as additive canonical change receipts for judgment/removal events

Do not add in-pack arbitrary executable `tools/` as a default transfer
mechanism.
