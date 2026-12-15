# ADR-0004: An ontology layer to improve answer accuracy

| | |
|---|---|
| Status | Accepted (2026-12-06, by the user) |
| Related | [ADR-0001](0001-cross-source-questions.md) (rules stay in documents), [SAD section 3.1a](../SAD.md), [project plan](../project-plan.md) tasks 2.2c, 2.4, 2.6, 3.2 |

## Context
The chatbot answers from two tools: AI Search over the documents and Genie over the gold tables. Accuracy is at risk in places that neither tool fixes on its own:
- **Names vs IDs:** "Kettlebright sea salt chips 150g", "Northline", "the online shop in the North" must resolve to `LM-SN-01`, `D01` and `ST-058`.
- **Ambiguous metrics:** "revenue", "sales", "volume". Net or gross? Does "qualifying volume" mean what doc 04 §4.1 says?
- **Time language:** "Q2 FY2026", "last quarter", "August". A week belongs to the period of its `week_start`, and the data ends on 28 Sep 2026.
- **Which document governs a rule:** the agent has to search the right document for the max discount, price ceiling, rebate tiers or allergens.
- **Retrieval misses:** a product left out of B2's peanut list gives a wrong total.
- **Declining:** competitors and forecasts are not in the data, and the chatbot must know that instead of guessing.

## Options
1. **No ontology.** Rely on table and column comments, Genie instructions and the system prompt.
   - \+ Least work.
   - − Vocabulary is scattered over many places, and nothing tests it.
2. **Light ontology.** A synonyms table plus a rule → document map.
   - \+ Covers the most common failures.
   - − Metrics, time language and retrieval misses remain.
3. **Full ontology.** One YAML source of truth covering entities, IDs and aliases, relationships, metric definitions, fiscal periods, the rule → document map and an out-of-scope list. It is turned into Unity Catalog tables, a **UC metric view**, Genie synonyms and instructions, chunk entity tags and a compact prompt section.
   - \+ Every consumer uses the same definitions, and it can be tested.
   - − The most work, and one more artefact to keep current.

## Decisions (by the user)
1. **Full ontology (option 3)**, built in stages: synonyms and the rule map → metrics and the metric view → chunk entity tagging.
2. **Pointers only for policy rules.** The ontology says *where* a rule lives (e.g. max discount by category → doc 02 §3.1, page 2). It does **not** store the values (25%, $5.50, 2.0%). The values are always retrieved from the document and cited, which keeps [ADR-0001](0001-cross-source-questions.md) as it is.
3. **Metrics in a Unity Catalog metric view**, `mv_sales_metrics` over `gold_sales_enriched`: net revenue, gross revenue, discount, units and promo share, defined once and used by Genie and the dashboard. Bundles have no metric view resource, so a bundle job runs the `CREATE VIEW … WITH METRICS` DDL and CI starts it. Fallback if the workspace rejects metric views: the same definitions as gold columns plus Genie instructions.

## Constraints kept
- **Still exactly 2 chatbot tools** (brief §5). The ontology reaches the agent through Genie (synonyms, metric view, instructions), the index (chunk entity tags) and the system prompt, never as a third tool.
- **Facts come from the data, vocabulary from the YAML.** Product, store and distributor entity rows are generated from bronze, so they cannot drift from the data. Aliases, metrics and rule pointers are curated in the YAML.

## Consequences
- New files: `larkmoor-lab/ontology/larkmoor.yaml`, its loader in the pipeline, and the metric view DDL.
- New tables: `ont_entities`, `ont_synonyms`, `ont_relationships`, `ont_metrics`, `ont_rule_references`.
- New CI tests:
  - every SKU, store and distributor in the data is in the ontology
  - no alias maps to two entities
  - every rule pointer names a document and page that exist in `docs_chunks`
  - the metric view's net revenue total equals `gold_sales_enriched`
- The evaluation set gains alias and paraphrase questions. The chatbot is scored **with and without** the ontology (task 3.2) to measure the gain. If the gain is negligible, it is reported honestly.

## Outcome (2026-12-14)
- **Built in the planned stages:** ontology tables (task 2.2c stage 1, checks O1–O7), the metric view (stage 2), chunk entity tags (task 2.4), synonyms and instructions in the Genie space (task 2.6), and the compact ontology in the chatbot prompt (task 2.8). Still exactly 2 chatbot tools.
- **Metric view:** the workspace accepted it, so the fallback was not needed. The deploy service principal had no Databricks SQL access at the time, so `metric_view_job` runs the DDL as a serverless Python task (`spark.sql`) instead of a SQL-warehouse task. Its net revenue (74,249,713.67) equals gold on every deploy.
- **Generated, not hand-written:** the metric view SQL, the Genie space and the chatbot prompt are generated from `ontology/larkmoor.yaml`, and tests fail if a generated file is out of date ([ADR-0006](0006-configuration-generated-as-code.md)).
- **Found while building the evaluation set (task 3.1):** the out-of-scope list includes margins, but doc 05 states the Q3 gross margin. The rule becomes "decline margins unless a document states them"; the prompt wording is fixed in task 3.3, and question ED8 checks it.
- **Not yet measured:** the accuracy gain. The with and without ontology scores are task 3.2, which waits for workspace access. If the gain is negligible, it is reported here honestly.
