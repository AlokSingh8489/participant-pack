# ADR-0001: How to answer questions that need both documents and tables

| | |
|---|---|
| Status | Proposed |
| Date | 2026-12-04 |
| Related | [ADR-0004](0004-ontology-layer.md): the ontology stores rule *pointers* (document, section, page), never rule values, so this decision stands |

## Context
4 of the 12 example questions (B1–B4 in the PRD) need a rule from a document and a computation over the data:

- **B1** Promotion policy breaches: the max discount per category, the 28-day maximum and one promotion at a time (doc 02)
- **B2** Revenue from peanut products: allergens (doc 07)
- **B3** Products above their category's price ceiling (doc 03)
- **B4** Northline rebate: tier thresholds and "the rate applies to all volume" (doc 04)

The chatbot has exactly 2 tools (AI Search, Genie). Genie sees only tables and cannot read documents.

## Options

**A. Agent-only orchestration.** The LLM retrieves the rule, then asks Genie in natural language over the plain sales, products and promotions tables.
- \+ No duplication of documents into data, so it stays true to "the document is the source".
- − Genie has to build overlap and duration logic and distributor-to-store joins from scratch every time. That is error-prone and slow.

**B. Encode the rules as data.** Add `ref_category_policy` (max discount, price ceiling) and `ref_rebate_tiers` tables, plus gold views such as `gold_promotion_breaches`.
- \+ Deterministic and easy to test.
- − It duplicates document content. The answer would cite a table, not the policy, so citations get weaker. It goes stale silently if a policy changes. It also only works for the questions we anticipated, while the reviewers will ask new ones.

**C. Hybrid: facts in gold, rules from the documents at runtime.** Gold tables pre-compute the hard-to-derive **facts**: promotion `duration_days`, `overlaps_other_promo`, `category`, `start_quarter` and distributor quarterly qualifying volume. The agent always retrieves the **rule** from the documents and passes the thresholds explicitly to Genie, which then only needs simple filters and arithmetic.
- \+ Genie queries become simple, so they are reliable.
- \+ The rule is cited from its document and page.
- \+ It generalises to unseen questions.
- \+ Policy changes flow through the documents.
- − It needs careful prompt design and more gold columns. The arithmetic (rebate = volume × rate) is delegated to Genie, so it must be stated precisely.

## Decision
**Option C (proposed).** Pre-compute facts in gold, keep rules in the documents, and have the agent retrieve the rule first and then query Genie.

## Consequences
- The gold design must anticipate the derived facts: duration, overlaps, start quarter and distributor volume.
- The system prompt includes a "documents first, then Genie with explicit thresholds" step for cross-source questions.
- The eval set must cover all 4 cross-source questions plus variants (another quarter, another distributor, another category) to show that the approach generalises.
- Allergens (B2) exist only in doc 07, so the agent must pull the full list of products containing peanuts from retrieval before querying. Retrieval needs a high enough `k` (or the catalog chunks need to keep whole tables) so that no product is missed.
