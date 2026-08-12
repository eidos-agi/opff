---
okf_version: "0.2"
opff_version: "0.2.0"
profile: opff
type: finance-concept
kind: account
opff_id: opff:demo:account:checking
title: "Fictional Everyday Checking"
account_class: asset
currency: USD
owner: opff:demo:legal-entity:family-services
institution: "Example National Bank"
mask: "4321"
source:
  provider: plaid
  account_id: acc_demo_checking_001
balance:
  value: 2410.55
  currency: USD
  as_of: 2026-08-08
verified:
  by: job:plaid-importer
  at: 2026-08-08
  method: "fictional fixture balance"
  stale_after: 2027-08-08
---

Everyday checking account used only in the public OPFF example pack.
