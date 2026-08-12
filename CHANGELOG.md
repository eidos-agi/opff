# Changelog

## 0.2.0 (draft) — 2026-08-10

- Separate `legal_entity` actors from `vendor` commercial relationships.
- Add `vendor_account` and `product` identities so descriptor or payment-account changes cannot masquerade as separate subscriptions.
- Add `agreement` commitments connecting payer entities to vendors.
- Add immutable `invoice` billing periods/line items and `entitlement` records for what an agreement provides.
- Require provenance-bearing `attribution` when transactions link to vendor accounts, products, agreements, or invoices.
- Validate invoice arithmetic and causal consistency across vendor, account, product, agreement, invoice, payment, and entitlement references.
- Add append-only `decision` and `outcome` records for interventions and measured effects.
- Add transferable `todo` records for unfinished human-management work.
- Add durable `interview` sessions and append-only `interview_turn` questions and answers.
- Add hashed `external_record` snapshots for consolidating finance context out of workflow systems.
- Add optional typed references from accounts, transactions, and recurring streams.
- Validate cross-reference existence and expected concept kind.
- Preserve strict compatibility with OPFF v0.1.1 packs.
- Fix frontmatter parsing for colon-bearing OPFF ids in YAML lists.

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
