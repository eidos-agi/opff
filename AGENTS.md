# Open Personal Finance Format

OPFF is an additive OKF profile for **personal / household finance packs** — not a finance app, not a bank connector, not capital diligence.

## Intention

Read **[INTENTION.md](INTENTION.md)** first.

## Rules

- Preserve OKF v0.2 trust and provenance.  
- Name: **OPFF** (Open Personal Finance Format). Never call it PFF or OFF in this repo.  
- Compose with EMF (policy/intent) and ORF (research); do not merge their jobs into OPFF.  
- Pack documents are source of truth; projections are optional.  
- Double-entry in YAML postings; legs must sum to zero when present.  
- Imported transactions keep immutable provider transaction ids.  
- Learning = versioned `categorization_rule` docs, not silent classifiers.  
- Secrets never in pack documents — credential-plane pointers only.  
- **Never commit real personal ledgers here** — anonymized examples only.  
- Personal plane only — never into AIC / Greenmark work packs.  
- Validator is stdlib-only: `python3 -m opff.validate --strict` before calling a pack published.  
- Sibling profiles: OKF/okflify, EMF, ORF, OPF, ODFW, ODDF — see README composition tree.
