# Product requirements document: Larkmoor sales assistant

| | |
|---|---|
| Status | v1.0: requirements final; delivery status in section 10 |
| Owner | `as1063` |
| Client | Larkmoor Foods, commercial team (fictional) |
| Last updated | 2026-12-14 |

## 1. Problem

Larkmoor's commercial team answers the same business questions by hand, every week. The answers sit in two places:

- **Documents**: 10 PDFs covering policies, contracts, plans, research and specifications. One of them (08, returns and recall) is a scan with no text layer.
- **Sales data**: 5 tables with weekly sales by store and product from January 2025 to September 2026, about 166k rows.

The most valuable questions need both sources at once. For example: "Which promotions broke the trade promotion policy?" needs the rules from document 02 and the promotion and product tables. Today someone has to read the policy, export the data and do the comparison in a spreadsheet.

## 1a. Environment and deviations from the brief
Checked against the real workshop workspace on 2026-12-05.

| Brief says | Actual environment | What we do |
|---|---|---|
| Catalog `ai_native_workshop` | The catalog is **`ai_workshop`** (confirmed with the user) | Everything lives in **`ai_workshop.as1063`** |
| Your schema exists | The schema does not exist in advance. Other participants' schemas are created by their bundles and owned by the deploy service principal. | The bundle creates `ai_workshop.as1063` |
| Source files in the shared read-only volume `/Volumes/ai_native_workshop/shared/larkmoor_data` | **There is no shared volume.** The data pack exists only locally (`data/`: 5 CSVs + 10 PDFs, 8.8 MB). | Data is committed to Git. The bundle creates the volume `ai_workshop.as1063.raw`, and CI uploads `data/` into it. See [ADR-0002](adr/0002-source-data-delivery.md). |

The engineering rules still hold: writes go only to `ai_workshop.as1063`, and nothing is deployed or uploaded by hand.

## 2. Users

| Persona | Who | What they need |
|---|---|---|
| **Commercial analyst** (primary) | Category managers, finance business partners, sales ops | Fast, sourced answers to ad-hoc questions in plain English |
| **Power analyst** | Analysts who already work in Claude | The same data and documents as tools inside Claude (MCP) |
| **Leadership** | CCO, CFO, regional heads | A dashboard of net revenue and promotion activity they can filter, and plain-English questions to the Genie space |
| **Platform team** | Larkmoor's data platform engineers | A product they can take over: tested, documented, deployed only through CI/CD |
| **Reviewer** | Workshop `ai-native-reviewers` group | Access to the apps, dashboard, Genie Agent and the GitHub repo (see ADR-0003) |

## 3. Questions the product must answer

### 3.1 From the documents
| # | Example | Source |
|---|---|---|
| D1 | Max discount allowed on a Snacks promotion | 02 Trade promotion policy |
| D2 | Shelf life of Puffwick Butter Popcorn | 07 Product specification catalog |
| D3 | Hours to notify stores of a Class I recall | 08 Returns and recall (scanned) |
| D4 | Top purchase driver in 2026 consumer research | 09 Consumer research summary |

### 3.2 From the tables
| # | Example | Tables |
|---|---|---|
| T1 | Total net revenue, Q2 FY2026 | sales |
| T2 | Region with the highest net revenue in FY2025 | sales, stores |
| T3 | Units of Kettlebright Sea Salt 150 g sold in West, Aug 2026 | sales, stores, products |
| T4 | Top 3 products by net revenue, Q1 FY2026 | sales, products |

### 3.3 From both together (the differentiator)
| # | Example | Document rule | Data |
|---|---|---|---|
| B1 | Q2 FY2026 promotions that broke policy, and which rule | 02: per-category max discount (Snacks 25%, Beverages 20%, Breakfast 15%, Sauces & Spreads 20%), max 4 weeks / 28 days, one promotion per product per region at a time | promotions, products |
| B2 | Net revenue from products containing peanuts, Q2 FY2026 | 07: allergens per product | sales, products |
| B3 | Products listed above their category's price ceiling | 03: ceilings (Snacks $5.50, Beverages $6.30, Breakfast $6.00, Sauces & Spreads $4.50) | products |
| B4 | Northline volume rebate, Q2 FY2026 | 04: qualifying volume = net revenue of all stores Northline supplies, incl. Online North; tiers 0 / 1.5 / 2.0 / 2.5% at $1.45M / $2.0M / $2.95M; the tier's rate applies to all volume | sales, stores, distributors |

### 3.4 Must decline
Questions answered by neither source, for example "Which competitor sells the most kettle chips in the West?" The assistant says it does not have the information. It must not guess.

The out-of-scope topics are listed in the ontology: competitors and market share, forecasts, costs, margins and profit, periods without data (before January 2025 or after September 2026), rebates for distributors other than Northline, and stock, deliveries and invoices. A topic is declined **only when no document states the answer**: doc 05 states the Q3 FY2026 gross margin, so that question is answered from doc 05 (found while building the evaluation set, task 3.1; question ED8).

## 4. Functional requirements

| ID | Requirement | Priority |
|---|---|---|
| FR-0a | The bundle creates the schema `ai_workshop.as1063` and a managed volume `raw` in it | Must |
| FR-0b | CI uploads the repo's `data/tables/*.csv` and `data/pdfs/*.pdf` to `/Volumes/ai_workshop/as1063/raw/{tables,pdfs}/` on every `main` deploy. The upload is idempotent (overwrite) and nothing is uploaded by hand. | Must |
| FR-0c | Data contract check after the upload: 5 CSVs and 10 PDFs present, row counts match the brief (sales 165,984; products 40; stores 60; promotions 134; distributors 6). A mismatch fails the pipeline. | Must |
| FR-0d | The source path is one bundle variable (`source_volume_path`), so a shared volume could replace it later without code changes | Should |
| FR-1 | Load the 5 CSVs from the `raw` volume into bronze tables in `ai_workshop.as1063` through a Lakeflow pipeline | Must |
| FR-2 | Build gold tables for Genie and the dashboard, using week → month / quarter / year from `week_start` (calendar FY) | Must |
| FR-3 | Parse all 10 PDFs with `ai_parse_document`, including the scanned 08 | Must |
| FR-4 | Chunk the parsed text, keeping `doc_id`, `doc_title` and `page` on each chunk | Must |
| FR-5 | Index the chunks in Databricks AI Search with a Databricks-hosted embedding model | Must |
| FR-6 | Genie Agent over the gold tables, with table and column descriptions and example SQL | Must |
| FR-7 | Chatbot agent (MLflow `ResponsesAgent` from the Databricks agent app template, hosted Claude) with exactly two tools: document retrieval and Genie | Must |
| FR-8 | Every answer cites its sources: document title and page, or table name | Must |
| FR-9 | The chatbot declines when neither source has the answer | Must |
| FR-10 | Chatbot deployed as Databricks App `chat-as1063`, with a chat UI and a `POST /responses` endpoint | Must |
| FR-11 | MCP server deployed as Databricks App `mcp-as1063`, with at least `search_documents` and `query_sales` tools | Must |
| FR-12 | MCP tools shown working from Claude Code | Must |
| FR-13 | AI/BI dashboard: net revenue by quarter, region and category; promotion activity; at least 1 filter | Must |
| FR-14 | Reviewer group gets CAN USE on both apps and access to Genie and the dashboard | Must |
| FR-O1 | Ontology YAML (`ontology/larkmoor.yaml`) defining entities, aliases, relationships, metrics, fiscal periods, rule → document pointers (**no rule values**) and the out-of-scope list ([ADR-0004](adr/0004-ontology-layer.md)) | Must |
| FR-O2 | Pipeline builds `ont_entities`, `ont_synonyms`, `ont_relationships`, `ont_metrics`, `ont_rule_references`; product, store and distributor entities are generated from bronze | Must |
| FR-O3 | UC metric view `mv_sales_metrics` over `gold_sales_enriched`, created by a CI-run bundle job; used by Genie and the dashboard | Must |
| FR-O4 | Genie space uses the synonyms and the metric view; chunks carry entity tags that the index can filter on | Must |
| FR-O5 | The chatbot prompt includes a compact ontology (aliases, metrics, rule pointers, out of scope), still with exactly 2 tools | Must |
| FR-15 | Evaluation set (about 30 questions or more) with independently computed expected answers, scored with MLflow with and without the ontology; tool-call tracing | Should (optional extra in the brief; needed to show the ontology's gain) |
| FR-16 | Design-system skill used for the chat UI and the deck | Could |
| FR-17 | Power BI report | Won't (this round) |

## 5. Non-functional requirements

| Area | Requirement |
|---|---|
| Deployment | Only through the GitHub Actions pipeline (ADR-0003; the brief says GitLab): tests on every push, `bundle validate` then `bundle deploy` on `main`. No manual deploys. |
| Testing | Offline tests for pipeline logic, chunking, the tools package, both apps' tools, the ontology, and every generated file (up to date, no policy values). Every deploy then checks the live result against ground truth: data contract, retrieval, Genie, chatbot, MCP server, dashboard. All run in CI. |
| Security | No secrets or tokens in Git: CI credentials are GitHub Actions repository secrets, and local tokens come from the environment. The apps run with their own service principal and read only. Write only to my own schema. |
| Accuracy | Numeric answers match the gold-table ground truth exactly (to the cent). Document answers quote the right page. |
| Latency | Target under 20 s for single-source questions and under 45 s for multi-source questions (Genie dominates), measured end to end through `/responses` by the CI check. |
| Operability | A new engineer can deploy from the README alone. Single target environment. |
| Cost | Serverless compute only, small embedding endpoint, no always-on clusters. |

## 6. Out of scope
- Forecasting or ML models
- Data cleaning (the data is clean)
- A polished visual design
- More than one environment (dev, test, prod)
- Writing back to source systems, and per-user row-level security (the apps run with their own identity, as the brief specifies)

## 7. Success measures

| Measure | Target |
|---|---|
| Example questions answered correctly (12 in-scope) | 12/12 |
| Out-of-scope questions correctly declined | 100% of the eval set's decline cases |
| Answers with a correct source citation | 100% |
| Ontology gain | The extended eval set includes alias and paraphrase questions; accuracy **with** the ontology is higher than **without** it (both scored in MLflow, task 3.2) |
| Hidden reviewer questions (same style) | ≥ 85% correct on our own extended eval set (39 questions, task 3.1) |
| Pipeline | Green on `main`; every deploy traceable to a pipeline run |
| Handover | A fresh engineer deploys from the README without help |

## 8. Deliverables
README, this PRD, SAD, project plan, at least 1 ADR, kickoff deck (`docs/*.pptx`, 8–12 slides), demo video (8–12 min), methodology workbook.

## 9. Open questions
1. ~~My Sigmoid employee ID, which sets `<id>` in every resource name.~~ **Resolved 2026-12-05: `as1063`.** Schema `ai_workshop.as1063`, apps `chat-as1063` and `mcp-as1063`, repo `AlokSingh8489/participant-pack` on GitHub (ADR-0003; the brief's GitLab project is not used).
2. ~~Which Databricks-hosted Claude endpoint is available?~~ **Resolved 2026-12-05:** Sonnet, Opus and Haiku endpoints are all ready, including `databricks-claude-sonnet-5-5` and `databricks-claude-opus-5-5`. Embeddings: `databricks-gte-large-en` and `databricks-bge-large-en`. SQL warehouse: `7bbe2fca8b4e88bd` (Serverless Starter).
3. ~~Is the Genie API enabled for service principals?~~ **Resolved 2026-12-10:** the deploy service principal and the chatbot's own service principal both ask Genie questions through the conversation API (tasks 2.6 and 2.8).
4. ~~Deployment credential type?~~ **Resolved 2026-12-05:** OAuth M2M service principal `sp-ai-workspace-deploy` from CloudOps (replaced on 2026-12-15 by `sp-ai-worskhop-deploy`, ADR-0003), for GitHub Actions secrets only. Runners: GitHub-hosted `ubuntu-latest`.
5. ~~Where are the source files?~~ **Resolved 2026-12-05:** no shared volume exists; see section 1a and ADR-0002.
6. **Open:** do the organisers accept the GitHub repository in place of the brief's GitLab project ([ADR-0003](adr/0003-github-instead-of-gitlab.md))? To confirm before submission (task 4.7).
7. **Open:** workspace access has been off since 2026-12-14. Deploying tasks 3.1 and 3.4, and everything after them, waits for it.

## 10. Delivery status (2026-12-14)

| Requirement | Status | Evidence |
|---|---|---|
| FR-0a – FR-0d (schema, volume, CI upload, contract check, source path variable) | ✅ Met | Tasks 1.3, 1.5; every deploy uploads and checks the data |
| FR-1, FR-2 (bronze, gold) | ✅ Met | Tasks 2.1, 2.2a, 2.2b; gold checks pass and T1–T4 match the ground truth |
| FR-3 – FR-5 (parse, chunk, index) | ✅ Met | Tasks 2.3–2.5; doc 08 parsed by OCR; D1–D4 in the top 3 on every deploy |
| FR-6 (Genie) | ✅ Met | Task 2.6; 9 questions, including alias phrasings, match on every deploy |
| FR-7 – FR-10 (chatbot, citations, declines, app) | ✅ Met | Task 2.8; all 12 examples and the decline case correct through `/responses` (CI run 48502578901) |
| FR-11 (MCP server) | ✅ Met | Task 2.9; both tools called on every deploy |
| FR-12 (MCP from Claude Code) | 🔄 Ready | `.mcp.json`, `scripts/claude_mcp.sh` and the guide exist, and the token path is tested; the recorded call from Claude Code is part of the demo (task 4.11) |
| FR-13 (dashboard) | 🔄 Built, not deployed | Task 3.4; waits for workspace access |
| FR-14 (reviewer access) | ⏳ | Task 3.5 |
| FR-O1 – FR-O5 (ontology) | ✅ Met | Tasks 2.2c, 2.4, 2.6, 2.8; checks O1–O7 pass; metric view equals gold |
| FR-15 (evaluation) | 🔄 Set built, not scored | Task 3.1: 39 questions, every number computed twice; scoring is task 3.2 |
| FR-16 (design-system skill) | ⏳ Could | For the deck (task 4.6) |
| FR-17 (Power BI) | Won't | — |
| Latency | ⚠️ Partly | Document and cross-source questions within target; table questions 17–26 s against 20 s (task 3.3) |
| Success measures (section 7) | Partly measured | 12/12 examples and the decline case met; the extended-set score and the ontology gain need task 3.2 |
