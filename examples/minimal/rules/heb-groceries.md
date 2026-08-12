---
okf_version: "0.2"
opff_version: "0.2.0"
profile: opff
type: finance-concept
kind: categorization_rule
opff_id: opff:demo:rule:merchant-heb-groceries
title: "H-E-B → Groceries"
status: active
match:
  merchant_pattern: "(?i)\\bh-?e-?b\\b"
  account: opff:demo:account:checking
then:
  category: opff:demo:category:food-groceries
  confidence: 0.92
evidence:
  - opff:demo:txn:heb-2026-08-07
verified:
  by: human:daniel
  at: 2026-08-08
  method: "human-confirmed fictional merchant pattern"
---

Versioned categorization rule. Learning means proposing/promoting documents like this — not hidden weights.
