# Open Personal Finance Format

OPFF is an additive OKF profile for **personal / household finance packs** — not a finance app, not a bank connector, not capital diligence.

## Intention

Read **[INTENTION.md](INTENTION.md)** first.

## Rules

- Preserve OKF v0.2 trust and provenance.  
- Name: **OPFF** (Open Personal Finance Format). Never call it PFF or OFF in this repo.  
- Compose with EMF (policy/intent) and ORF (research); do not merge their jobs into OPFF.  
- **Import-class vs judgment-class:** immutable `source.*` facts vs `review` / rules / EMF policy — never rewrite import ids.  
- Pack documents are source of truth; projections and exporters are optional (see `tools/dally_export_opff.py`).  
- Double-entry in YAML postings; legs must sum to zero when present.  
- Imported transactions keep immutable provider `transaction_id` (optional `item_id`).  
- `review.status` ∈ {unreconciled, needs_human, reconciled}.  
- Operating packs: asset/liability accounts need `verified.stale_after` freshness.  
- Learning = versioned `categorization_rule` docs, not silent classifiers.  
- Secrets never in pack documents — credential-plane pointers only.  
- **Never commit real personal ledgers here** — anonymized examples only.  
- Personal plane only — never into AIC / Greenmark work packs.  
- Do **not** put private ticket numbers into SPEC.md (runbooks/notes only).  
- Validator is stdlib-only: `python3 -m opff.validate --strict` before calling a pack published.  
- Sibling profiles: OKF/okflify, EMF, ORF, OPF, ODFW, ODDF — see README composition tree.
