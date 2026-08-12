---
okf_version: "0.2"
opff_version: "0.2.0"
profile: opff
type: finance-concept
kind: transaction
opff_id: opff:demo:txn:heb-2026-08-07
title: "H-E-B grocery purchase"
posted_at: 2026-08-07
amount:
  value: -86.42
  currency: USD
account: opff:demo:account:checking
for_entity: opff:demo:legal-entity:family-services
vendor: opff:demo:vendor:heb
merchant: H-E-B
status: cleared
category: opff:demo:category:food-groceries
source:
  provider: plaid
  transaction_id: txn_demo_heb_001
  item_id: item_demo_checking_001
  account_id: acc_demo_checking_001
  pending: false
categorization:
  method: rule
  rule: opff:demo:rule:merchant-heb-groceries
  confidence: 0.92
  reviewed: true
review:
  status: reconciled
  reviewed_at: 2026-08-07T20:00:00-05:00
  by: human:daniel
postings:
  - account: opff:demo:account:checking
    amount: {value: -86.42, currency: USD}
  - account: opff:demo:account:expenses-groceries
    amount: {value: 86.42, currency: USD}
verified:
  by: human:daniel
  at: 2026-08-08
  method: "fictional cleared card transaction fixture"
---

Fictional grocery purchase. Immutable import id is `source.transaction_id`.
