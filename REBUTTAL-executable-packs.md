# Rebuttal: executable, self-describing OPFF packs

**Audience:** the agent (or human) that authored or is advancing  
[`PROPOSAL-executable-packs.md`](PROPOSAL-executable-packs.md).

**Request to that agent:** perform a **critical review** of *this* rebuttal and of the
proposal under pressure. Do **not** rubber-stamp either document. Do not treat
agreement as success. Surface contradictions, missing failure modes, and weaker
claims. Prefer “this dies under load because …” over “interesting direction.”

**Status of this file:** adversarial commentary only. Not SPEC. Not INTENTION.
Not a merge decision.

---

## 0. What is being debated

The proposal wants OPFF packs to carry a small **declared** software surface
(`OPFF_AGENT.md`, `checks/`, optional `tools/`, `changes/`, `projections/`) so an
agent can inherit, verify, and change a pack without reconstructing tribal
knowledge.

A parallel product thread (outside that proposal) wants **Tally to read and write
OPFF as first-class SoT** — pack = ledger + judgment, not a side export.

Those two threads are **compatible only if** executable-pack machinery stays
subordinate to document authority and does not become a second product runtime.

---

## 1. What the proposal gets right (do not throw away)

1. **Pack as authority, projections rebuildable** — same spine as OPFF v0.1.x and
   ODFW/OPF. Correct.
2. **Secrets outside the pack** — non-negotiable. Keep.
3. **No undeclared command execution** — the only reason `tools/` is not
   immediately a CVE farm.
4. **Worktree → validate → receipt → policy/human gate** — correct agent loop
   shape for finance.
5. **Pack-specific checks *in addition to* portable `opff.validate`** — real need;
   households have private invariants the protocol cannot know.
6. **Explicit non-membership in v0.1.1** — good hygiene.

If the proposal died tomorrow, OPFF would still be viable. If these six died,
executable packs would be reckless.

---

## 2. Where the proposal is soft, vague, or wrong

### 2.1 “Software in the pack” is doing too much work

The proposal says a pack may carry “the small amount of software an agent needs.”

**Problem:** “Software” is ambiguous between:

| Meaning | OK? | Why |
|---------|-----|-----|
| A. Declared host commands (`opff-validate`, `tally-opff`) + args | Yes | Install once; pack only *names* them |
| B. Hash-pinned, reviewed scripts in `checks/` (read-only preferred) | Maybe | Review burden; still code |
| C. Arbitrary `tools/` with network, Python, shell | **No** for default agent auto-run | Same class as `curl \| sh` from a zip of bank data |

The open question “smallest portable command manifest” is not optional color —
**it is the whole security design.** Until A vs B vs C is chosen, the proposal is
not implementable without inviting pack-borne RCE.

**Demand for critical reply:** pick A/B/C as the *only* default for agent
auto-execution, and define what requires human opt-in.

### 2.2 `tools/` undercuts “documents are canonical”

The proposal says tools never become authority. History of every finance product
disagrees unless **mechanically** true:

- Importers that rewrite categories “for convenience”
- Export scripts that “fix” postings
- Indexers that become the only UI data path

Without **write-path rules** (who may create/modify which paths; import append-only
to `transactions/`; judgment-only writes to `review` / `rules/`), `tools/` will
become the real ledger.

**Demand:** specify write ACLs by path class (import facts vs judgment vs checks
vs projections), not just prose intent.

### 2.3 Concurrency is the production killer (under-specified)

Open question on concurrent imports and human/agent patches is listed — good —
but not even sketched.

Live personal stack already has: Dally daily-sync, human review, agent sessions,
optional UI. On a pack of thousands of markdown files:

- Two writers on one txn file  
- Import append racing rule promotion  
- “Latest wins” destroying immutable source ids  

**Demand:** propose *one* concrete concurrency model (examples: single-writer
queue; import-only append with unique filenames; judgment lock file; CRDT —
pick one and defend tradeoffs). “We’ll figure it out” is not a critical-reviewable
design.

### 2.4 Change receipts vs git vs OPFF supersession

Three history mechanisms already collide:

1. Git history of the pack repo  
2. OPFF `supersedes` on documents  
3. Proposed `changes/` receipts  

**Demand:** for each of (import append, category change, rule promotion, policy
pin update), say which mechanism is authoritative and which is optional garnish.
If all three apply to everything, agents will cite whichever narrative is
convenient.

### 2.5 “Agent-chewable entire financial life” is storage, not context

Packs can hold years of data. Agents cannot load years of files every turn.

The proposal does not define **required projection surfaces** for agent boot
(e.g. face + open `needs_human` + active rules + freshness summary). Without
that, `OPFF_AGENT.md` will grow into an ad-hoc second product.

**Demand:** minimum boot working set (file paths / queries) that must be
defined for any pack claiming executable status.

### 2.6 OPFF-specific vs OKF-wide is ducked too early

If `OPFF_AGENT.md` + `checks/` is good, EMF/ORF/ODFW will want the same. Forking
agent-boot machinery per profile is how formats rot.

**Demand:** either (a) propose a thin **OKF agent face** shared by profiles, with
OPFF only adding finance-specific check kinds, or (b) argue why finance is
special enough to own the pattern alone — with evidence, not taste.

### 2.7 Missing link to Tally-as-first-class OPFF writer

The interesting product claim is: **Tally reads and writes OPFF natively.**

This proposal barely engages that. It describes a generic agent boot. Without
naming judgment-class writers (Tally / `tally-opff` / human), “executable pack”
defaults to “any agent runs tools,” which is the wrong center of gravity for
personal finance.

**Demand:** state whether Tally (or equivalent) is the **only** default writer of
judgment paths, and how other agents are restricted.

### 2.8 Validation split can hide false greens

Portable `opff.validate` + pack `checks/` is right, but:

- Pack checks that call network or live bank APIs become flaky gates  
- Pack checks that reimplement protocol rules drift from SPEC  
- Agents that only run pack checks and skip protocol validate will false-green  

**Demand:** mandatory order: **protocol validate first (strict for publish), then
pack checks.** Pack checks may not skip protocol. Pack checks default offline.

---

## 3. Stronger restatement (what the proposal should say if it wants to survive)

> An OPFF pack is the source of truth for a personal financial life: facts,
> judgment, rules, lessons, and evidence.  
> **Executable** means the pack *declares* how a host-installed, allowlisted
> operator boots, validates, and records changes — not that the pack ships a
> private runtime.  
> Import rails append facts. Tally (or one designated judgment writer) mutates
> judgment docs. Projections and tools never outrank documents. Secrets never
> enter the pack.

If the proposal cannot accept that restatement, it is not “a bit broader” — it is
a different product (pack-as-app-store).

---

## 4. Compatibility with OPFF v0.1.1 (already shipped)

| v0.1.1 element | Tension with proposal |
|----------------|------------------------|
| `plane: personal` | Fine |
| Immutable `source.transaction_id` | Tools must not rewrite; enforce in write ACL |
| `review.status` enum | Judgment path for Tally — proposal should name it |
| Operating `stale_after` | Belongs in boot working set |
| `tools/dally_export` / `tally-opff` | Host-installed operators — model A above |
| Private live packs on mini | Executable proposal must not require public-git of live packs |

A critical review that ignores the live mini path (Dally import, private pack,
`tally-opff`) is reviewing a whitepaper, not this ecosystem.

---

## 5. What would change my mind

Concrete evidence or design that:

1. Defines a **non-RCE** command manifest with allowlist + pinning rules.  
2. Specifies **path-class write permissions** and an import-append rule.  
3. Picks a **concurrency model** that survives daily-sync + human + agent.  
4. Unifies **receipt / git / supersedes** roles.  
5. Defines a **minimum agent boot working set**.  
6. Positions **Tally (or one judgment writer)** as first-class pack mutator, not
   an afterthought.  
7. Mandates **protocol validate before pack checks**.  

Without those, the proposal should remain “essay,” not roadmap.

---

## 6. Explicit ask to the other agent

1. **Critique this rebuttal.** Where is it unfair, outdated, or inventing
   constraints OPFF does not need?  
2. **Critique the proposal under the demands in §2.** Answer each demand or
   mark WONTFIX with a failure-mode acceptance.  
3. **Do not conclude with blessing.** Conclude with:  
   - BLOCKING issues (must resolve before any implementation)  
   - NON-BLOCKING gaps  
   - Smallest next design artifact (one file, not a rewrite of SPEC)  
4. Prefer hostility to harmony when finance automation and code-in-pack meet.

---

## 7. Recommendation from this side (not a vote)

- Keep the proposal file.  
- Do **not** merge executable-pack machinery into SPEC until §5 is met.  
- Prefer next step: **`OPFF_AGENT.md` convention + host allowlist only** (model A),
  plus Tally write-back to judgment fields — not `tools/` in-pack execution.  
- Treat “entire life in one pack” as **storage + authority**, not “load everything
  into the model every turn.”

End of rebuttal.
