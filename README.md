# OPFF — Open Personal Finance Format

[![CI](https://github.com/eidos-agi/opff/actions/workflows/validate.yml/badge.svg)](https://github.com/eidos-agi/opff/actions/workflows/validate.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**A protocol / standard — not a ledger warehouse.** This repo is the **spec + validator + anonymized examples**. Real household packs live private (e.g. next to personal finance tools); this repository does not own your money data.

**OPFF v0.1.1** is an additive profile of [OKF v0.2](https://github.com/eidos-agi/okflify). Every OPFF document is a valid OKF document. Renderers that know only OKF display it correctly and ignore profile keys.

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
is not part of OPFF v0.1.1. **[Rebuttal](REBUTTAL-executable-packs.md)** challenges
that proposal; intended for critical review, not blessing.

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
```

See [examples/minimal](examples/minimal).

## Optional operator tools

Import-class stores can project into OPFF. Protocol examples stay fictional.

```bash
python3 tools/dally_export_opff.py --demo --out /tmp/opff-demo --strict
python3 tools/tally_opff.py doctor   # when installed against a local pack
```

Exporters are **not** part of the pack contract.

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
