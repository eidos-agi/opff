# OPFF intention (load-bearing)

Read this before the SPEC. If a field does not serve these intentions, do not add it.

## 1. What OPFF is

**Open Personal Finance Format** is an additive OKF v0.2 profile for **personal / household finance packs**: accounts, transactions, categories, categorization rules, and recurring streams — with provenance, reconciliation state, and agent policy pins.

It is **not** a bank, a Plaid client, Beancount, a tax product, capital diligence (ODDF), or a warehouse proof pack (ODFW).

## 2. Authority boundaries (compose, don't merge)

| Layer | Owns |
|-------|------|
| **OKF** | Bundle tree, trust ladder, `verified` / `stale_after` / sources |
| **EMF** | Human intent and durable policy (“never auto-transfer”, review thresholds) |
| **ORF** | Graded research (tax, insurance, loan mechanics) |
| **OPFF** | Ledger facts and reviewable rules for *this* personal life |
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

## 5. Learning without black boxes

Auto-categorization “learns” only by **proposing and promoting versioned `categorization_rule` documents** under human or EMF-gated review. Hidden model weights are not the source of category truth.

## 6. Privacy

- Never commit real account numbers, SSNs, full PANs, or live access tokens.  
- Prefer masks, last-4, and provider opaque ids.  
- Credential material lives on a **credential plane** (e.g. Knox) — packs hold locators, not secrets.  
- Public examples must be obviously fictional.

## 7. Size vision

A full personal-finance life should remain **agent-chewable** (order of megabytes of structured text, plus optional attachments). Prefer atomic documents over dumps.
