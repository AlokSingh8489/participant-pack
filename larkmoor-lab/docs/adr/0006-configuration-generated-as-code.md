# ADR-0006: Generate the Genie space, dashboard, prompt and metric view from committed sources

| | |
|---|---|
| Status | Accepted (2026-12-14, by the user; applied since task 2.2c) |
| Related | [ADR-0004](0004-ontology-layer.md), [SAD sections 3.1a, 3.2a, 3.3 and 3.5](../SAD.md), [README "Develop"](../../../README.md) |

## Context
Four parts of the product are configuration, not code:

| Part | What it is |
|---|---|
| UC metric view `mv_sales_metrics` | `CREATE VIEW … WITH METRICS` DDL with YAML inside |
| Genie space | A `serialized_space` JSON: tables, synonyms, instructions, example SQL, benchmarks |
| Chatbot system prompt | About 3,200 tokens of rules plus the compact ontology |
| AI/BI dashboard | A `.lvdash.json`: datasets, widgets, filters |

Much of their content is the same vocabulary: metric definitions, aliases, the fiscal rule and the out-of-scope list from `ontology/larkmoor.yaml` (ADR-0004). The usual way to make a Genie space or a dashboard is to click it together in the UI and export the JSON. Constraints: nothing is deployed by hand, every change is reviewed in a PR, and the ontology must stay the single source of the vocabulary.

## Options
1. **Build in the UI, export, commit the export.**
   - \+ Fastest first version; the UI validates the format.
   - − Exports are large, ID-heavy JSON that is hard to review. The ontology vocabulary is copied in by hand and drifts. A change made in the UI is lost on the next deploy unless someone exports it again.
2. **Hand-write the files.**
   - \+ Reviewable.
   - − The same vocabulary is typed into four places, and nothing notices when they disagree.
3. **Generate each file with a script from small curated sources plus the ontology, commit the output, and test that it is up to date.**
   - \+ The vocabulary is written once. A change to the ontology changes all four files in one PR, and the diff shows exactly what each consumer will get.
   - \+ Tests can check rules across files, for example that no policy value appears in the prompt or the Genie example SQL (ADR-0001).
   - − Four generators to maintain. The Genie and dashboard JSON formats are not fully documented, so the generators follow Databricks reference exports and the first deploy is the real test.

## Decision
**Option 3.** Each generated file is committed, and the bundle deploys the committed file:

| Generator | Sources | Output |
|---|---|---|
| `scripts/build_metric_view.py` | ontology `metrics` and `metric_view` | `src/metric_view/mv_sales_metrics.sql` |
| `scripts/build_genie_space.py` | `src/genie/genie_space.yaml` + ontology | `src/genie/larkmoor.geniespace.json` |
| `scripts/build_prompt.py` | the rules written in the script + ontology | `src/chat_app/agent_server/system_prompt.md` |
| `scripts/build_dashboard.py` | the script itself (datasets, layout) | `src/dashboard/larkmoor_sales.lvdash.json` |

`scripts/vendor_tools.py` follows the same rule for code: it copies `src/larkmoor_tools` into each app, and a test fails if a copy differs.

## Consequences
- **Edit the source, never the output.** Every generator has `--check`, and a test fails in CI if a committed output is stale. Changes made in the Databricks UI are overwritten by the next deploy.
- **The first deploy is the format test** for the Genie space and the dashboard. The Genie space deployed and answered all 9 check questions (task 2.6). The dashboard (task 3.4) has not been deployed yet, because workspace access is off.
- **Post-deploy checks prove the result, not just the file:** the metric view total, the Genie answers, the chatbot answers and the dashboard dataset totals are all checked against the ground truth on every deploy.
- **A new engineer** runs the generators' `--check` loop from the README to see that the repo is consistent.
