# OPFF vNext delivery plan

**Owner:** Paseo/Codex execution until an explicit operational gate requires
Daniel.

**Target:** Tally reads and writes OPFF as its first-class source of truth;
Dally submits source proposals; projections are disposable; transfers preserve
meaning, provenance, history, rules, and unfinished work without pack-borne RCE
or false-green validation.

## Operating rules

- Public work uses anonymized fixtures only.
- Real personal finance remains on the personal Reeves plane.
- Canonical records and receipts are append-only. Only uncommitted staging and
  projections may be deleted or quarantined.
- Pack code never selects an executable. Host capabilities evaluate rules and
  gate effects.
- No service restart, money movement, cancellation, vendor contact, or live
  source-of-truth cutover occurs as an implicit part of implementation.
- Model and code decisions proceed autonomously. Daniel is needed only for an
  explicit live-write/cutover authorization or a credential/key ceremony.

## Phases and gates

| Phase | Status | Deliverable | Exit proof |
|---|---|---|---|
| 0. External model survey | complete | `RESEARCH-opff-data-models.md` | Primary models mapped by authority class; rejected complexity named |
| 1. Core semantic contract | complete | `DESIGN-opff-vnext-core-contract.md` | Exact fields, paths, writers, references, lifecycle, money, coverage, and transfer claims |
| 2. Immutable history | complete | `opff/change_chain.py`, `opff/revision.py` | Delete/rewrite/fork/stale-lifecycle/rollback canaries fail closed |
| 3. Canonical commit transaction | complete public proof | `opff/commit.py` | Lock, expected-head CAS, prospective validation, no-clobber writes, receipt-last, fsync, anchor advance, and both crash-window recoveries |
| 4. Rebuildable read model | complete public proof | `opff/projection.py` | Same pack/head produces the same bounded boot snapshot; invalid head produces no projection |
| 5. Host transfer verification | pending | Tally-owned Ed25519 verifier and key authorization | Envelope signature, expiry, manifest, pack id, and expected head all verify before writes |
| 6. Private read-only adapter | complete bounded proof | `reeves-opff-v1/tally_opff_read.py` | Anchored migrated canary rebuilds from empty state; adapter rejects legacy/partial packs |
| 7. Dally proposal adapter | pending | Typed source change sets | Replay is idempotent; pending/posting/modification/removal events preserve prior bytes and provider identity |
| 8. Shadow parity | partial | Bounded private comparison receipts | Snapshot bytes and normalized semantics reconcile; live Tally/Dally transaction and freshness gaps are measured but unresolved |
| 9. First canonical write | explicit operational gate | One low-risk Tally judgment revision | Exactly one receipt commits; stale concurrent request fails; rebuild reproduces the result |
| 10. OPFF source-of-truth cutover | explicit operational gate | Legacy databases become caches/projections | Empty-database rebuild, restart recovery, rollback detection, freshness gates, and observed operation all pass |
| 11. Public SPEC promotion | pending after private proof | Reviewed additive SPEC version | No private data/ticket ids; compatibility and threat-model review complete |

## Public proof completed

The current branch now proves:

- Separate source observations, Tally judgments, and journal entries.
- Exact decimal money and balanced postings.
- People, addresses, legal entities, ownership, vendors, agreements,
  obligations, durable interview responses, accounts, and source connections.
- Consent and bounded coverage that cannot claim complete while omitting a
  declared product.
- Collection receipts whose overall status is derived from every surface.
- Additive provider removal with original transaction bytes retained.
- Receipt actor, writer role, record class, path, and canonical committer ACLs.
- Host lock, expected-head compare-and-swap, prospective validation, receipt-last
  commit, external anchor update, and deterministic interrupted-commit recovery.
- Deterministic bounded views for pack status, identity, obligations, open work,
  rules/policy, source health, and recent changes.
- Transfer structure and canonical signing bytes while returning a blocking
  `signature_unverified` result instead of false green.

## Private integration sequence

1. Create or use the private personal `reeves-opff-v1` repo on internal disk.
2. Vendor or depend on the exact public OPFF commit containing the public proof.
3. Implement a read-only Tally adapter over `opff.projection`; do not alter the
   running writer path.
4. Copy the private canary pack into a migration workspace and create a genesis
   inventory. Never run the destructive exporter against the native copy.
5. Rebuild a fresh private projection and emit parity receipts against current
   Tally/Dally state. Do not copy comparison data into this public repo.
6. Add a Dally proposal translator; keep credentials, cursors, and transient
   sync state host-owned.
7. Add host Ed25519 verification and authorized-key storage outside the pack.
8. Run crash, stale-head, replay, provider-removal, and projection-rebuild
   canaries on the private copy.
9. Present one operational gate for the first low-risk judgment append.
10. Observe before considering source-of-truth cutover.

## Private evidence completed

- Four immutable migration canaries preserve the do/learn sequence; the source
  snapshot and earlier canaries were not overwritten.
- The current canary preserves 117/117 legacy files byte-for-byte, validates its
  revision chain, and passes normalized chain-tip and transaction-split parity.
- The read adapter rebuilds 216 active records from the anchored canary.
- Read-only live comparison found matching account counts but only 500 operating
  pack transactions versus 4,522 active Dally transactions.
- Strict validation of the live operating pack currently fails on 66 stale
  account records. No schema error rule was observed.

## BLOCKING

- Host Ed25519 verification and authorized key lifecycle.
- Dally proposal replay and provider lifecycle parity across all active,
  pending, modified, and removed transactions.
- Full live account identity, balance, transaction, history-window, and source-gap
  reconciliation; equal counts alone are insufficient.
- Fresh operating account evidence; a stale pack cannot pass strict publication.
- Explicit authorization before the first write to a live personal pack.

## NON-BLOCKING

- Full FIBO, ISO 20022, ACTUS, FHIR, DMN, CEL, or Rego implementations.
- Distributed writers, CRDTs, or a third daemon.
- A database required by the format.
- Public SPEC promotion before private evidence exists.
- UI redesign.

## Next autonomous action

Build a read-only Dally-to-vNext proposal canary covering every currently active
and removed transaction, then emit one bounded semantic parity receipt. Stop
before changing the running Tally writer or live pack.
