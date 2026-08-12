# OPFF external data-model survey

**Status:** research crosswalk only. Not SPEC and not an implementation claim.

## Question

Which existing public data models should OPFF borrow from so that one personal
finance pack can transfer financial facts, judgments, provenance, rules, and
unfinished work between humans and agents?

## Conclusion

No existing model is an OPFF replacement. The useful models cover different
authority classes:

- FDX, UK Open Banking, ISO 20022, and Plaid describe imported observations.
- Beancount and XBRL GL describe journals, postings, balances, and lots.
- Actual describes practical personal-finance normalization, schedules, and
  rules.
- GLEIF, FIBO, and vCard distinguish people, legal entities, ownership, roles,
  addresses, and contacts.
- ACTUS and Schema.org describe agreements, obligations, invoices, and expected
  cash-flow terms.
- PROV-O describes evidence lineage and the human, agent, or job responsible for
  an assertion.
- FHIR QuestionnaireResponse and iCalendar VTODO provide durable interview and
  task semantics.
- BagIt, RO-Crate, and TUF provide complementary transfer integrity, context,
  signing, freshness, and rollback concepts.
- CEL, Actual rules, DMN, and Rego show how rules can remain declarative while a
  host engine owns evaluation and effects.

OPFF should define a small canonical model and publish mappings to these
standards. It should not import their XML, RDF, JSON-LD, API, or ontology
machinery as a mandatory pack runtime.

## Source and import models

| Model | What it gets right | OPFF should borrow | OPFF should reject |
|---|---|---|---|
| [ISO 20022 Business Model](https://www.iso20022.org/iso20022-repository/business-model) | Shared financial business components across payments, cards, securities, and cash management | Mappings for account, party, agent, cash entry, payment status, reversal, and chargeback | ISO messages or XML as canonical OPFF storage |
| [FDX API](https://developer.financialdataexchange.org/learn-about-fdx-api-v6-0-0) | Permissioned consumer-finance exchange across accounts, consent, transactions, liabilities, investments, tax, and payroll | Provider connection, consent scope, source account, transaction, liability, investment, and tax/payroll observation fields | Treating an API response or access token as the source of truth |
| [UK Open Banking](https://openbankinguk.github.io/read-write-api-site2/standards/v3.1.3/resources-and-data-models/aisp/images/Account%20and%20Transaction%20API%20Specification/) | Explicit consent permissions, expiration, historical windows, beneficiaries, direct debits, standing orders, statements, and party details | `consent`, `coverage_window`, `beneficiary`, `direct_debit`, `standing_order`, `statement`, and creditor/debtor observations | Assuming a successful connection proves complete historical coverage |
| [Plaid Transactions](https://plaid.com/docs/api/products/transactions/) | Added, modified, and removed synchronization; pending-to-posted links; cursors | Provider event state, pending/posted lineage, removal observations, cursor and collection-window receipts | Physically deleting an OPFF transaction because Plaid reports it in `removed` |
| [Plaid Liabilities](https://plaid.com/docs/api/products/liabilities/) | Distinguishes balances, APRs, statement amounts, minimum payments, due dates, and loan terms | Point-in-time liability observations and source freshness | Treating cached balances as timeless account facts |
| [Plaid Investments](https://plaid.com/docs/api/products/investments/) | Separates securities, holdings, lots, and investment transactions | Security identifiers, position and lot observations, settlement dates, fees, quantity, price, and corporate-action lineage | Assuming provider security or account IDs can never change |

### Required import corrections

1. A source connection needs consent scope, validity period, requested history,
   observed coverage, provider cursor, last success, and explicit limitations.
2. A provider transaction removal is a new source lifecycle observation. It is
   never permission to delete the prior OPFF record.
3. Pending and posted transactions are distinct source observations linked by
   provider lineage. They must not be silently collapsed.
4. Provider IDs remain immutable evidence, but OPFF logical identity must allow
   account and security lineage when a provider changes IDs after relinking or a
   corporate action.
5. Every balance, liability term, holding, and price needs `observed_at`, source,
   and freshness. It is not a durable current fact merely because it imported.

## Ledger and personal-finance models

| Model | What it gets right | OPFF should borrow | OPFF should reject |
|---|---|---|---|
| [Beancount](https://beancount.github.io/docs/index.html) | Dated directives, exact double-entry postings, commodities, costs, prices, balance assertions, and documents | Accounts, postings, commodities, tax lots, cost basis, price observations, balance assertions, and open/close lifecycle events | Making one ledger syntax carry identity, evidence collection, interviews, and work management |
| [XBRL Global Ledger](https://www.xbrl.org/int/gl/2015-03-25/GLTFTA-REC-2015-03-25.html) | Drill-down from journal headers to entry detail, source documents, tax, maturity, and terms | Journal and line concepts, debit/credit semantics, posting dates, and document references | Full XBRL taxonomy and XML complexity |
| [Actual transaction model](https://actualbudget.org/docs/api/reference/) | Raw imported payee, normalized payee, provider ID, linked transfers, integer amounts, cleared state, schedules, and staged rules | Raw counterparty text separate from normalized vendor; explicit transfers; exact amounts; schedules; rule stages, conditions, and actions | Mutable database rows and physical deletion as canonical history |
| [Actual rules](https://actualbudget.org/docs/budgeting/rules/) | Human-readable conditions and actions with pre/default/post stages | A minimal categorization and review rule vocabulary with priority, stage, rationale, and provenance | Silent learned rules or unrestricted executable hooks |
| [Firefly III](https://github.com/firefly-iii/firefly-iii) | Double-entry personal finance, recurring transactions, rules, goals, and savings pots | Recurring-flow and savings-goal concepts | Copying an application's database model into a transfer protocol |

The practical split is:

- `transaction_observation` preserves exactly what the import rail reported.
- `transaction_judgment` records vendor normalization, category, transfer match,
  reconciliation, confidence, and rationale.
- `journal_entry` records balanced accounting treatment derived from one or more
  source observations.

Those records can refer to each other, but no judgment writer may revise source
bytes.

## People, legal entities, vendors, and ownership

| Model | What it gets right | OPFF should borrow | OPFF should reject |
|---|---|---|---|
| [GLEIF LEI Level 2](https://www.gleif.org/en/lei-data/access-and-use-lei-data/level-2-data-who-owns-whom) | Legal name, legal form, registration, registered and headquarters addresses, status, and direct/ultimate parent relationships | Legal-entity identity, registration authority and ID, formation, status, addresses, ownership evidence, and validation dates | Requiring an LEI for a person or ordinary personal LLC |
| [FIBO](https://spec.edmcouncil.org/fibo/index.html) | Separates legal persons, organizations, ownership, control, executive authority, and economic interests | Distinct relationship records for ownership, control, signing authority, beneficiary status, and management roles | Requiring the full OWL ontology or reasoning engine |
| [W3C vCard](https://www.w3.org/TR/vcard-rdf/) | Structured people, organizations, names, addresses, contacts, roles, and revisions | Structured, time-bounded addresses and contact points with sensitivity labels | Treating every vendor, person, and legal entity as the same generic party |
| [Schema.org OwnershipInfo](https://schema.org/OwnershipInfo) | Lightweight ownership periods and owned objects | A broad interoperability mapping for ownership assertions | Schema.org's deliberately loose validation as OPFF's normative schema |

OPFF therefore needs separate `person`, `household`, `legal_entity`, `vendor`,
and `vendor_account` kinds. A vendor may link to a legal entity, but a merchant
relationship is not itself proof of legal identity. Ownership, control,
authority, and beneficiary status should be dated relationship records, not
fields overloaded onto an entity.

## Agreements, obligations, and work

| Model | What it gets right | OPFF should borrow | OPFF should reject |
|---|---|---|---|
| [ACTUS](https://www.actusfrf.org/taxonomy) | Separates contract terms from algorithms that generate expected cash-flow events | Agreement role, counterparty, notional, dates, terms, expected event schedule, and a strict split between known terms and assumptions | Institutional derivatives breadth in the first personal profile |
| [Schema.org Invoice](https://schema.org/Invoice) | Billing period, customer, provider, amount due, minimum payment, due date, status, and scheduled payment | A baseline invoice and payment-obligation crosswalk | Using loose web vocabulary instead of exact OPFF money and provenance rules |
| [FHIR QuestionnaireResponse](https://fhir.hl7.org/fhir/questionnaireresponse.html) | Stable question IDs, typed answers, completion status, subject, respondent, recorder, and retained question text | Separate interview template and response; stable question IDs; subject/respondent/recorder; durable typed answers; amendment status | Health-specific patient and encounter semantics |
| [iCalendar VTODO](https://www.rfc-editor.org/rfc/rfc5545.html) | Start, due, completion, status, recurrence, reminders, and delegation | TODO timing, recurrence, completion evidence, and optional reminders | Letting calendar state overwrite OPFF task history |

An `agreement` stores terms. An `obligation` stores what must happen under those
terms. An `invoice` is one observed demand. A `scheduled_payment` is an expected
or authorized payment. An actual transaction remains separate. This prevents a
forecast, bill, and payment from becoming one mutable object.

## Provenance, lifecycle, and transfer

| Model | What it gets right | OPFF should borrow | OPFF should reject |
|---|---|---|---|
| [W3C PROV-O](https://www.w3.org/TR/prov-o/) | Entity, Activity, Agent, generation, use, derivation, primary source, revision, attribution, delegation, invalidation, and role | A normative conceptual mapping for source evidence, import/review activities, actors, revisions, and lifecycle events | RDF as a required pack representation |
| [ActivityStreams Tombstone](https://www.w3.org/TR/activitystreams-vocabulary/#dfn-tombstone) | A deletion event can retain former type and deletion time | `former_kind`, effective time, actor, and reason on additive removal events | Replacing or erasing the original record with a tombstone |
| [BagIt, RFC 8493](https://www.rfc-editor.org/rfc/rfc8493.html) | Hierarchical payload manifests, checksums, byte counts, sender metadata, and complete-versus-valid distinction | A transfer manifest, file hashes, count, bytes, sender, pack ID, creation time, and strict path safety | Treating a valid snapshot as proof that no newer history was removed |
| [RO-Crate](https://github.com/ResearchObject/ro-crate/releases) | Root metadata plus files, people, organizations, software, provenance, and conformance context | Root pack metadata, `conforms_to`, and contextual actor/tool descriptors | Mandatory JSON-LD processing |
| [TUF metadata](https://theupdateframework.io/docs/metadata/) | Signed roles, versions, hashes, sizes, expiry, snapshots, delegation, and rollback/freeze resistance | Signed expected head, key roles, expiry, path authority, and host-held last-seen head | Implementing all of TUF before a private transfer canary proves the need |

PROV-O supplies semantic history. The OPFF change chain supplies committed pack
membership. A BagIt-like manifest supplies portable snapshot integrity. A
TUF-inspired detached expected-head signature supplies external recency and
anti-rollback evidence. None of those alone covers all four jobs.

## Rules and execution

| Model | Best use in OPFF | Constraint |
|---|---|---|
| [Actual rules](https://actualbudget.org/docs/budgeting/rules/) | First-version transaction categorization and review rules | Fixed OPFF conditions and actions only |
| [CEL](https://cel.dev/overview/cel-overview) | Future portable expression language for pure computation | Pin language version and input schema; no I/O or effects; host evaluator only |
| [DMN](https://www.omg.org/dmn/) | Human-readable decision tables | Borrow the table concept, not the full runtime |
| [Rego](https://www.openpolicyagent.org/docs/policy-language) | Optional host writer-ACL and authorization policy | Too heavy for required categorization rules; errors must fail closed |

The pack should carry rules, declared inputs, expected outputs, version, and test
examples. It should not select an executable. Tally or another host engine
validates the pack, evaluates a supported rule language in a bounded context,
and separately gates any proposed write or external effect.

## Canonical OPFF profile map

The smallest coherent profile set is:

1. **Identity:** people, household, legal entities, addresses, ownership,
   beneficiary, control, and authority relationships.
2. **Source:** sources, connections, consent, coverage, cursors, collection
   receipts, and immutable provider observations.
3. **Ledger:** accounts, transactions, transfers, journal entries, balances,
   positions, lots, prices, and valuations.
4. **Counterparty:** normalized vendors, raw aliases, vendor accounts, and
   products.
5. **Obligation:** agreements, obligations, invoices, entitlements, recurring
   flows, and expected payments.
6. **Judgment:** review, reconciliation, categorization, attribution, and rules.
7. **Management:** budgets, goals, decisions, outcomes, TODOs, interviews, and
   durable answers.
8. **Provenance and lifecycle:** activities, agents, evidence, revision,
   supersession, removal, voiding, merger, and restoration.
9. **Transfer:** immutable inventory, change chain, validation receipt, detached
   expected-head envelope, capability requirements, and sensitivity metadata.

These are profiles inside one pack, not separate services. A record should be
separate only when its authority, provenance, lifecycle, or writer differs.

## Immediate schema decisions

The external models support these changes before OPFF is promoted to a new
SPEC version:

1. Keep provider observations, Tally judgments, and balanced journal entries as
   separate immutable records.
2. Add consent and coverage semantics to `source_connection`; collection success
   without a bounded window cannot produce `complete`.
3. Define pending, posted, modified, reversed, and provider-removed transaction
   lineage as additive source events.
4. Expand `legal_entity` and add dated ownership, control, authority, and
   beneficiary relationship records.
5. Keep vendor normalization and vendor aliases separate from legal identity.
6. Define agreement terms separately from obligations, invoices, expected
   payments, and actual transactions.
7. Separate interview questions/templates from responses while retaining exact
   question text and stable IDs in durable answers.
8. Map the common record envelope to PROV-O concepts without requiring RDF.
9. Define a BagIt-like transfer manifest and TUF-inspired detached head envelope
   around the existing change chain.
10. Standardize a small Actual-like rule DSL before considering CEL; reserve
    Rego for host policy rather than pack categorization.

## Smallest next artifact

The first artifact is now
[`DESIGN-opff-vnext-core-contract.md`](DESIGN-opff-vnext-core-contract.md). It
expands the original proposed slice only where a referenced object or required
proof would otherwise be undefined:

`household`, `person`, `address`, `legal_entity`, `ownership_interest`,
`source_connection`, `collection_receipt`, `account`,
`transaction_observation`, `vendor`, `transaction_judgment`, `journal_entry`,
`agreement`, `obligation`, `interview_response`, `lifecycle_event`, and the
detached `transfer_envelope`.

The contract specifies required fields, writer role, immutable identity,
supersession rules, lifecycle behavior, and external-model mappings. Its
anonymized validator canaries must remain green before the vNext inventory
expands.
