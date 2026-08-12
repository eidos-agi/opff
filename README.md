# OPFF — Open Personal Finance Format

[![CI](https://github.com/eidos-agi/opff/actions/workflows/validate.yml/badge.svg)](https://github.com/eidos-agi/opff/actions/workflows/validate.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**A protocol / standard — not a ledger warehouse.** This repo is the **spec + validator + anonymized examples**. Real household packs live private (e.g. next to personal finance tools); this repository does not own your money data.

**OPFF v0.2.0 draft** is an additive profile of [OKF v0.2](https://github.com/eidos-agi/okflify). Every OPFF document is a valid OKF document. The validator remains compatible with v0.1.1 packs.

```text
OKF  — knowledge and trust                 https://github.com/eidos-agi/okflify
EMF  — human intent and durable memory     https://github.com/eidos-agi/emf
ORF  — research / investigation packs      https://github.com/eidos-agi/orf
OPF  — product graph                       https://github.com/eidos-agi/opf
ODFW — spreadsheet → bronze proof          https://github.com/eidos-agi/odfw
OPFF — personal finance packs              (this repo)
```

**Read [SPEC.md](SPEC.md).** **[INTENTION.md](INTENTION.md)** is load-bearing.

**[Proposed executable packs](PROPOSAL-executable-packs.md)** explores a future
where a pack can carry its own declared agent boot and validation surface. It
is not part of the OPFF protocol. **[Rebuttal](REBUTTAL-executable-packs.md)** challenges
that proposal; intended for critical review, not blessing.

The design-only vNext work is tracked in
**[the transferable-pack design](DESIGN-opff-vnext.md)**,
**[the external model survey](RESEARCH-opff-data-models.md)**, and the opt-in
**[`opff-vnext-core-1` contract](DESIGN-opff-vnext-core-contract.md)**. These are
private-canary inputs, not a claim that vNext is part of the published SPEC.
**[The delivery plan](PLAN-opff-vnext-delivery.md)** records completed proofs and
the gates before Tally can treat OPFF as its live source of truth.

OPFF keeps ledger facts (accounts, transactions, rules, reconciliation) separate from:

- **EMF** policies (“do not auto-transfer”, review thresholds)
- **ORF** research (tax, insurance, loans)
- **OPF** product promises (if you ship a finance *product*)

Personal finance **never** belongs in AIC or Greenmark work packs (`plane: personal` only).

## Install

```bash
git clone https://github.com/eidos-agi/opff.git
cd opff
python3 -m pip install -e .
```

## Validate

```bash
python3 -m opff.validate --selftest
python3 -m opff.validate --strict examples/minimal
opff-validate --strict examples/minimal
```

## What it checks

| Rule | Level |
|------|--------|
| `okf_version: "0.2"` + `profile: opff` | error |
| `plane: personal` only | error |
| Immutable `source.transaction_id` | error |
| Optional `source.item_id` non-empty if present | error |
| `review.status` ∈ unreconciled / needs_human / reconciled | error |
| Balanced `postings` when present | error |
| Legal-entity, vendor, vendor-account, product, agreement, invoice, entitlement, decision, and outcome shapes | error |
| Invoice arithmetic, billing periods, immutable ids, and product references | error |
| Provenance-bearing transaction attribution for causal links | error |
| Transferable TODO status, priority, ownership, and references | error |
| Durable interviews, append-only turns, and answer linkage | error |
| Offline external-record snapshots and SHA-256 integrity | error |
| Typed references between financial concepts | error |
| Operating asset/liability `verified.stale_after` | warn (error under `--strict` if past) |
| Secret-ish strings in docs | error |

## Minimal shape

```text
path/to/household-pack/
  index.md              # face (type: household)
  log.md                # append-only timeline
  accounts/*.md
  transactions/*.md
  categories/*.md
  rules/*.md            # categorization_rule
  recurring/*.md        # optional
  legal_entities/*.md
  vendors/*.md
  vendor_accounts/*.md
  products/*.md
  agreements/*.md
  invoices/*.md
  entitlements/*.md
  decisions/*.md
  outcomes/*.md
  todos/*.md
  interviews/*.md
  interview_turns/*.md
  external_records/*.md
```

See [examples/minimal](examples/minimal).

## Optional operator tools

Import-class stores can project into OPFF. Protocol examples stay fictional.

```bash
python3 tools/dally_export_opff.py --demo --out /tmp/opff-demo --strict
python3 tools/tally_opff.py doctor   # when installed against a local pack
```

Exporters are **not** part of the pack contract.

## Experimental engine v0.1

`opff-engine` validates the pack strictly, then maps a logical command declared
in `OPFF_AGENT.md` to fixed argv in a host-owned registry outside the pack. It
runs read-only commands only, without a shell or inherited secrets.

```yaml
---
opff_agent_version: "0.1"
commands:
  - id: tally-status
    access: read_only
---
```

```json
{
  "version": 1,
  "commands": {
    "tally-status": {
      "access": "read_only",
      "argv": ["/absolute/path/to/tally-opff", "status"],
      "timeout_seconds": 30
    }
  }
}
```

```bash
opff-engine validate /path/to/pack
opff-engine run /path/to/pack tally-status --registry /trusted/host-commands.json
```

The JSON result is an execution receipt. V0.1 does not execute pack-borne code,
accept pack-supplied arguments, run mutating commands, or write into the pack.

## Family map

| Format | Repo | Role |
|--------|------|------|
| OKF / okflify | [okflify](https://github.com/eidos-agi/okflify) | Base + HTML renderer |
| EMF | [emf](https://github.com/eidos-agi/emf) | Intent / durable memory |
| ORF | [orf](https://github.com/eidos-agi/orf) | Research packs |
| OPF | [opf](https://github.com/eidos-agi/opf) | Product graph |
| ODFW | [odfw](https://github.com/eidos-agi/odfw) | Spreadsheet → bronze proof |
| **OPFF** | **[opff](https://github.com/eidos-agi/opff)** | **Personal finance packs** |
| Map | [eidos-memory-labs](https://github.com/eidos-agi/eidos-memory-labs) | Studies / links the family |

## Privacy

Public examples use **fictional** institutions and ids. Never commit live balances, PANs, or access tokens here.

## License

MIT — Eidos AGI
