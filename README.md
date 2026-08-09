# Open Personal Finance Format

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**OPFF** is an additive profile of [OKF v0.2](https://github.com/eidos-agi/okflify) for **personal / household finance packs**.

```text
OKF  — knowledge and trust
EMF  — human intent and durable memory
ORF  — research / investigation packs
OPF  — product graph
ODFW — spreadsheet → bronze proof packages
OPFF — personal finance packs (this repo)
```

OPFF keeps ledger facts (accounts, transactions, rules, reconciliation) separate from:

- **EMF** policies (“do not auto-transfer”, review thresholds)  
- **ORF** research (tax, insurance, loans)  
- **OPF** product promises (if you ship a finance *product*)

This repo is **spec + validator + anonymized examples only**. Real ledgers stay private (local / reevux plane). Personal finance **never** belongs in AIC or Greenmark packs.

## Intention

**[INTENTION.md](INTENTION.md)** is load-bearing. Read it before writing a pack.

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
# or
opff-validate --strict examples/minimal
```

## Export + tally-opff (optional operator)

Import-class stores (local Dally) can project into OPFF. Protocol repo examples stay fictional.

```bash
# demo pack
python3 tools/dally_export_opff.py --demo --out /tmp/opff-demo --strict

# live operator on mac-mini (private pack under ~/.reeves/opff/packs/live)
python3 tools/tally_opff.py build --limit 500 --days 90
python3 tools/tally_opff.py doctor
python3 tools/tally_opff.py status
python3 tools/tally_opff.py review --limit 20
```

See [INTENTION.md](INTENTION.md). Exporters/operators are not part of the pack contract; packs remain portable.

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

See [SPEC.md](SPEC.md) and [examples/minimal](examples/minimal).

## Privacy

Public examples use **fictional** institutions and opaque ids. Never commit live balances, full account numbers, or access tokens to this repository.
