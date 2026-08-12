---
okf_version: "0.2"
opff_version: "0.2.0"
profile: opff
type: finance-concept
kind: transaction
opff_id: opff:demo:txn:example-storage-2026-07
title: "Fictional July storage payment"
posted_at: 2026-07-02
amount: {value: -25.00, currency: USD}
account: opff:demo:account:checking
for_entity: opff:demo:legal-entity:family-services
vendor: opff:demo:vendor:example-storage
vendor_account: opff:demo:vendor-account:example-storage-family
product: opff:demo:product:storage-unit-small
agreement: opff:demo:agreement:storage-unit
invoice: opff:demo:invoice:example-storage-2026-07
attribution:
  status: confirmed
  method: invoice_match
  by: job:invoice-importer
  at: 2026-07-02
  evidence:
    - opff:demo:invoice:example-storage-2026-07
merchant: "EXAMPLE STORAGE"
status: cleared
source:
  provider: plaid
  transaction_id: txn_demo_storage_2026_07
  item_id: item_demo_checking_001
  account_id: acc_demo_checking_001
postings:
  - account: opff:demo:account:checking
    amount: {value: -25.00, currency: USD}
  - account: opff:demo:account:expenses-storage
    amount: {value: 25.00, currency: USD}
verified:
  by: job:plaid-importer
  at: 2026-07-02
  method: "fictional cleared payment fixture"
---

The payment is linked through explicit invoice evidence, not merchant-string similarity.
