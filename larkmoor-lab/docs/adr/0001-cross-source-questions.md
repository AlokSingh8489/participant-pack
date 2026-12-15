# ADR-0001: How to answer questions that need both documents and tables

| | |
|---|---|
| Status | Accepted (2026-12-14, by the user) |
| Date | Proposed 2026-12-04; accepted 2026-12-14 after it was built and checked |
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
**Option C.** Pre-compute facts in gold, keep rules in the documents, and have the agent retrieve the rule first and then query Genie.

## Consequences
- The gold design must anticipate the derived facts: duration, overlaps, start quarter and distributor volume.
- The system prompt includes a "documents first, then Genie with explicit thresholds" step for cross-source questions.
- The eval set must cover all 4 cross-source questions plus variants (another quarter, another distributor, another category) to show that the approach generalises.
- Allergens (B2) exist only in doc 07, so the agent must pull the full list of products containing peanuts from retrieval before querying. Retrieval needs a high enough `k` (or the catalog chunks need to keep whole tables) so that no product is missed.

## Outcome (2026-12-14)
Built as decided, and checked on every deploy:

| Part of the decision | Where it is | Evidence |
|---|---|---|
| Facts in gold | `gold_promotions_enriched` (`duration_days`, `overlaps_other_promo`, `start_fiscal_quarter`, category), `gold_distributor_quarterly_volume`, `gold_products` (task 2.2b) | 11 of 11 `dq_gold_checks` pass; Northline Q2 FY2026 volume 2,393,649.38 including Online North matches the ground truth |
| No rule values in data | Gold, ontology (pointers only, [ADR-0004](0004-ontology-layer.md)), Genie space, chatbot prompt | Tests fail if the prompt holds a policy value or a Genie example SQL uses a number its question does not state |
| Documents first, then Genie with explicit thresholds | Chatbot system prompt (task 2.8) | CI run 48502578901: B1–B4 answered correctly through `/responses` by the deployed app (13/13 with the other examples), each citing the policy page; traces show the document search before the Genie question |
| B2 must not miss a product | Chunking keeps tables whole and never crosses a page (task 2.4) | Each page of doc 07 is one chunk, so one search returns the whole allergen table; the default `k` of 5 is enough |

Still to show: the 8 cross-source variants in the extended evaluation set (other quarters, distributors, categories and allergens) are scored in task 3.2. Latency is the cost of this design: "both" questions take 27–32 s, within the 45 s target.
