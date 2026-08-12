# OPFF intention (load-bearing)

Read this before the SPEC. If a field does not serve these intentions, do not add it.

## 1. What OPFF is

**Open Personal Finance Format** is an additive OKF v0.2 profile for **personal / household finance packs**: legal actors, vendors, vendor accounts, products, agreements, invoices, entitlements, accounts, transactions, rules, decisions, TODOs, durable human interviews, and measured outcomes — with provenance, reconciliation state, and agent policy pins.

It is **not** a bank, a Plaid client, Beancount, a tax product, capital diligence (ODDF), or a warehouse proof pack (ODFW).

## 2. Authority boundaries (compose, don't merge)

| Layer | Owns |
|-------|------|
| **OKF** | Bundle tree, trust ladder, `verified` / `stale_after` / sources |
| **EMF** | Human intent and durable policy (“never auto-transfer”, review thresholds) |
| **ORF** | Graded research (tax, insurance, loan mechanics) |
| **OPFF** | Financial facts, counterparties, commitments, reviewable rules, and measured outcomes for *this* personal life |
| **OPF** | A *product* that may *use* OPFF (dashboard/agent promises) — optional |

Agents must not quietly promote a categorization, forecast, or research note into “money truth.”

### Production reference split (not a dependency)

Lived personal-finance systems often split **import** from **judgment**. Treat that as a measured pattern, not a vendor lock-in:

| Rail (class) | Job | Belongs in OPFF as |
|--------------|-----|--------------------|
| **Import-class** (e.g. a local Plaid/sync daemon) | Fetch, store opaque provider ids, prove freshness, hand off rows | `account` / `transaction` **facts**, immutable `source.*`, optional pack digests |
| **Judgment-class** (e.g. categorize/CFO loops) | Categories, review queues, ceilings, kill-proof | `categorization_rule`, `review`, EMF **policy** pins — never rewrite import ids |
| **Product-class** (optional UI/agent plane) | What a product promises | **OPF**, not OPFF ledger truth |

OPFF is the **portable pack contract** between those rails. It does **not** embed any sync engine, daemon, port, or launchd unit. Optional exporters may project an import-class store into OPFF; the pack remains authority once written.

## 3. Personal plane only

- Packs are **local-first** and **personal**.  
- **Hard boundary:** personal finance content **never** lands in AIC, Greenmark, or other work warehouses.  
- Runtime home for product dogfood is the **reevux** plane, not gmux/amux.  
- This protocol repo ships **anonymized fixtures only**. Real ledgers stay private.

## 4. Source of truth

1. **Pack documents** (Markdown + YAML) are the system of record.  
2. **No database is required** by the format.  
3. Double-entry discipline lives **in the YAML** (`postings` that sum to zero).  
4. Optional projections (Beancount, SQLite, dashboards) are **derived**, never authoritative.  
5. Imported rows are **immutable** by institution/provider transaction id; corrections are superseding documents or explicit review fields — not silent rewrites.
6. Canonical documents are not physically deleted; removal, cancellation, and correction are additive records.

## 5. Financial identity and causality

OPFF distinguishes who acts from who sells:

- A `legal_entity` is a financial actor capable of owning accounts, entering agreements, owing, receiving, or authorizing.
- A `vendor` is a commercial counterparty relationship with aliases, services, and payment history.
- A `vendor_account` identifies which customer relationship at a vendor is billed without carrying credentials.
- A `product` identifies what the vendor sells and whether its billing is recurring, usage-based, one-time, or hybrid.
- An `agreement` connects a payer legal entity, vendor account, and products and explains why obligations or payments exist.
- An `invoice` identifies the billed period and line items; an `entitlement` records what the agreement provides.
- A `decision` records an authorized or proposed intervention without erasing history.
- An `outcome` records what subsequent evidence says happened.
- A `todo` preserves known unfinished management work, its owner, blockers, and next action.
- An `interview` and append-only `interview_turn` records preserve what a human already taught prior agents.
- An `external_record` preserves finance-relevant task or workflow history so the pack remains understandable without the original service.

A vendor may optionally reference its known juridical `legal_entity`, but the two records are not interchangeable. The commercial relationship and the legal identity have different histories and authority.

Merchant descriptors and payment-account changes are discovery hints, not proof of separate vendor accounts or agreements. Duplicate-billing judgments require confirmed causal attribution, not string grouping.

## 6. Learning without black boxes

Auto-categorization “learns” only by **proposing and promoting versioned `categorization_rule` documents** under human or EMF-gated review. Hidden model weights are not the source of category truth.

## 7. Privacy

- Never commit real account numbers, SSNs, full PANs, or live access tokens.  
- Prefer masks, last-4, and provider opaque ids.  
- Credential material lives on a **credential plane** (e.g. Knox) — packs hold locators, not secrets.  
- Public examples must be obviously fictional.

## 8. Size vision

A full personal-finance life should remain **agent-chewable** (order of megabytes of structured text, plus optional attachments). Prefer atomic documents over dumps.
