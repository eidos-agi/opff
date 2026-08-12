---
okf_version: "0.2"
opff_version: "0.2.0"
profile: opff
type: finance-concept
kind: invoice
opff_id: opff:demo:invoice:example-storage-2026-07
title: "Fictional July storage invoice"
status: paid
vendor: opff:demo:vendor:example-storage
vendor_account: opff:demo:vendor-account:example-storage-family
payer: opff:demo:legal-entity:family-services
agreement: opff:demo:agreement:storage-unit
issued_at: 2026-07-01
billing_period: {start: 2026-07-01, end: 2026-07-31}
source:
  provider: example-storage
  invoice_id: inv_fixture_2026_07
line_items:
  - description: "Small storage unit monthly service"
    product: opff:demo:product:storage-unit-small
    amount: {value: 25.00, currency: USD}
tax: {value: 0.00, currency: USD}
credits: {value: 0.00, currency: USD}
total: {value: 25.00, currency: USD}
verified:
  by: job:invoice-importer
  at: 2026-07-01
  method: "fictional invoice fixture"
---

The immutable invoice id and billing period provide causal evidence that a bank descriptor cannot.
