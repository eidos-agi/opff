---
okf_version: "0.2"
opff_version: "0.2.0"
profile: opff
type: finance-concept
kind: agreement
opff_id: opff:demo:agreement:storage-unit
title: "Fictional storage unit agreement"
agreement_kind: service
status: ended
payer: opff:demo:legal-entity:family-services
vendor: opff:demo:vendor:example-storage
vendor_account: opff:demo:vendor-account:example-storage-family
products:
  - opff:demo:product:storage-unit-small
expected_amount: {value: 25.00, currency: USD}
interval: monthly
started_at: 2026-01-01
ended_at: 2026-07-31
verified:
  by: human:daniel
  at: 2026-08-10
  method: "fictional agreement fixture"
---

The terms explain why payments existed; separate records identify the seller, customer account, and product.
