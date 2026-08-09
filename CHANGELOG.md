# Changelog

## 0.1.1 — 2026-08-08

- INTENTION: import-class vs judgment-class production split (portable contract; no vendor lock-in).
- `source.item_id` optional on transactions (institution/item opaque id alongside immutable `transaction_id`).
- `review.status` enum: `unreconciled` | `needs_human` | `reconciled`.
- Operating packs: asset/liability accounts SHOULD carry `verified.stale_after`; past `stale_after` warns (errors in `--strict`).
- Tools: `tools/dally_export_opff.py` + `opff.dally_export` for real Dally `plaid_transactions` → OPFF.
- Tools: `tools/tally_opff.py` — doctor/build/status/review on a local pack (mac-mini operator).
- Measured failures from live personal rails: freshness, review queue, immutable import keys.

## 0.1.0 — 2026-08-08

- Initial OPFF (Open Personal Finance Format) as additive OKF v0.2 profile.
- Core kinds: `household` face, `account`, `transaction`, `category`, `categorization_rule`, `recurring`.
- Stdlib validator with `--selftest` and `--strict`.
- Anonymized minimal example pack (fictional Plaid-shaped ids).
- INTENTION: personal plane, pack-as-truth, no DB, learning via versioned rules.
