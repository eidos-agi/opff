# Proposal: executable, self-describing OPFF packs

**Status:** revised after critical review — not part of the OPFF protocol.

## Resolution

The code-carrying model below is rejected as the default. A pack may declare
logical command ids in `OPFF_AGENT.md`, but executable code, fixed argv, and
runtime authority live in a separate host engine and host-owned registry.

The experimental `opff-engine` v0.1 implements only strict protocol-first
validation and read-only host commands. It does not execute pack-borne code,
accept pack-supplied arguments, or write canonical documents. Mutating commands
remain blocked until path ACLs and concurrency are defined.

The remainder of this document preserves the original proposal and its design
questions for review history.

## The idea

An OPFF pack may carry the small amount of software an agent needs to inherit,
check, and safely change that pack. The pack remains the source of truth; its
code makes that truth inspectable and testable.

```text
household-pack/
  index.md                  # canonical finance documents
  accounts/ transactions/ rules/ evidence/
  OPFF_AGENT.md             # compact agent boot contract
  checks/                   # validation and reconciliation checks
  tools/                    # optional local import/export helpers
  changes/                  # optional append-only change receipts
  projections/              # optional, rebuildable derived views
```

## Boundaries

- Canonical truth remains the pack documents and immutable evidence.
- `checks/` travels with the pack and can enforce pack-specific invariants in
  addition to the portable OPFF validator.
- `tools/` and `projections/` are optional adapters: they may import, export,
  or index data, but never become the authority.
- Secrets stay outside the pack; adapters hold only credential-plane locators.
- An agent must not execute an undeclared command blindly. `OPFF_AGENT.md`
  declares the supported boot/check commands and their pinned environment.

## Suggested agent loop

1. Read `OPFF_AGENT.md` and the face document.
2. Run the declared read-only checks.
3. Write a patch in an isolated worktree.
4. Run strict validation and pack checks.
5. Leave a change receipt with actor, purpose, evidence, checks, and revision.
6. Require the relevant EMF policy or human review before an effectful change.

## Why propose this

The aim is an agent-chewable, portable personal-finance life: data, evidence,
rules, and the means to verify them travel together. A database, ledger tool,
or dashboard may be regenerated from the pack, but does not replace it.

## Open questions

- What is the smallest portable command manifest that avoids arbitrary-code
  execution while remaining useful?
- Which receipt fields become format-level requirements versus pack convention?
- How should concurrent imports and human/agent patches be reconciled?
- Should this be shared OKF machinery rather than OPFF-specific evolution?
