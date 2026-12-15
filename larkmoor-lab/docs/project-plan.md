# Project plan: Larkmoor sales assistant

| | |
|---|---|
| Duration | 4 weeks from workshop day. Work started 2026-12-04; submission is due at the end of week 4 |
| Status (2026-12-14) | M0–M2 reached. Phase 3 half done and paused: workspace access is temporarily off, so 3.1 and 3.4 are finished locally and not pushed. Phase 4 documents finalised meanwhile (4.1–4.5) |
| Mode | Individual, AI-assisted (Claude Code). Decisions recorded in the methodology workbook. |
| Related | [PRD](PRD.md), [SAD](SAD.md), [ADRs](adr/) |

## Approach
Build in this order: **requirements → tech stack → architecture → a thin vertical slice → widen → harden → document and demo**.

The first goal is one question answered end to end through CI/CD, deployed with all components on the critical path, by the end of week 2. After that the work is breadth and quality, not wiring.

## Phases and milestones

### Phase 0: Plan (days 1–2)
| Task | Output | Status |
|---|---|---|
| Read the brief and source documents | Notes on rules in docs 02, 03 and 04 | ✅ |
| Requirements | [PRD.md](PRD.md) | ✅ draft |
| Tech stack and architecture | [SAD.md](SAD.md) | ✅ draft |
| Key decision: cross-source questions | [ADR-0001](adr/0001-cross-source-questions.md) | ✅ proposed; accepted 2026-12-14 (task 4.5) |
| Ground-truth answers for the 12 example questions | Moved to task 2.0 | ➡️ |
| Resolve open questions (employee ID, Claude endpoint, Genie API, CI credentials) | PRD section 9 closed | ✅ 2026-12-05 (Genie for service principals confirmed 2026-12-10) |

**M0: Plan approved.** ✅ Reached 2026-12-05: open questions closed, ADR-0002 and ADR-0003 accepted.

### Phase 1: Setup and configuration (week 1)
The goal is to be "good to go": every connection, credential and empty deploy path works before any product code is written.

| # | Task | Output | Status |
|---|---|---|---|
| 1.1 | **Connect Claude Code to the Databricks workspace.** This is where the agent, apps, tables and dashboard will live. Install the Databricks CLI (≥ 0.250) and run `databricks auth login` (U2M OAuth) to create a named profile, e.g. `larkmoor`. Check access with `databricks current-user me` and `databricks catalogs list`. Add the Databricks managed MCP servers (UC functions, Genie, AI Search) to Claude Code so it can inspect the schema, run read-only SQL and test Genie and retrieval during development. | Working `larkmoor` profile; Claude Code MCP config (no tokens in Git) | ✅ CLI + SSO profile done 2026-12-05; MCP servers deferred to Phase 2, then to 2.9 (managed MCP servers not enabled in the workspace, see N3) |
| 1.2 | **Confirm the workspace resources.** Found: the catalog is `ai_workshop` (not `ai_native_workshop`), the schema `as1063` does not exist yet (the bundle creates it), and there is **no shared source volume**. SQL warehouse `7bbe2fca8b4e88bd`; Claude and embedding endpoints are ready. `ai_parse_document` checked 2026-12-05 on docs 02 and 08 from the `raw` volume: no errors, and OCR on the scanned doc 08 extracts the recall table (Class I → 4 hours). Genie API (`/api/2.0/genie/spaces`) responds for both my login and the deploy service principal. CLI 1.30 bundles support `vector_search_endpoints`, `vector_search_indexes` and `genie_spaces`. | PRD section 1a; ADR-0002 | ✅ 2026-12-05 |
| 1.3 | **GitHub repo and CI/CD skeleton** ([ADR-0003](adr/0003-github-instead-of-gitlab.md): GitHub Actions in `AlokSingh8489/participant-pack` instead of a GitLab project). Bundle root `larkmoor-lab/`. Add a minimal `databricks.yml` (1 target) declaring the schema `ai_workshop.as1063` and the volume `raw`, and `.github/workflows/ci.yml` (lint → test → validate on every push; deploy on `main`). Commit `data/` to the repo, but not the credentials PDF. Add the repository secrets (OAuth M2M service principal from CloudOps). | First green pipeline that creates the schema and volume | ✅ 2026-12-05: PR #1 merged; CI deploy created `ai_workshop.as1063` + volume `raw` (owner: deploy service principal) |
| 1.4 | **AI Search endpoint.** Required because the brief's AI Search index (§4.2, §5) must live on an endpoint, and none exists in the workspace (checked 2026-12-05). Create it early because provisioning can be slow. Declare it in the bundle (`vector_search_endpoints` is supported) so CI creates it. | Endpoint `vs-as1063` `ONLINE` | ✅ 2026-12-05: PR #3 merged; CI created `vs-as1063`, state ONLINE (serving compute is provisioned only when an index is created) |
| 1.5 | **Source data delivery through CI** ([ADR-0002](adr/0002-source-data-delivery.md)). After `bundle deploy`, a CI step copies `data/tables` and `data/pdfs` to `/Volumes/ai_workshop/as1063/raw/` (overwrite), then runs a data contract check: 5 CSVs, 10 PDFs, row counts sales 165,984 / products 40 / stores 60 / promotions 134 / distributors 6. A mismatch fails the pipeline. | Source files in the `raw` volume, uploaded by CI only | ✅ 2026-12-05: PR #2 merged; CI uploaded 5 CSVs + 10 PDFs to `raw/`, all verified by size |

> **Rule for 1.1:** the local Claude Code connection is for **development and inspection only**: reading data, running ad-hoc SQL, `bundle validate`, and testing tools against dev resources. Every deploy (`bundle deploy`) goes through CI (GitHub Actions, ADR-0003). Local auth uses the developer's own OAuth login. CI uses a separate service principal.

**M1: Good to go.** Claude Code is connected to the workspace, all resources are confirmed, CI creates the schema and volume, and CI uploads the source data, which passes the contract check. ✅ Reached 2026-12-05 (tasks 1.1–1.5).

### Phase 2: Build tables, documents and agents (week 2)
All of this is built as bundle resources and deployed by CI, never by hand.

**How we work in Phase 2: one task at a time.**
1. Before a task starts: agree its goal, inputs, outputs and "done when" check (the columns below).
2. Build it on its own branch, with tests, and open **one PR per task**.
3. Merge (by me). CI deploys and runs it.
4. Check the result in Databricks against "done when", and record it in the plan and the methodology workbook.
5. **Stop and review** before the next task starts.

**2a. Tables** (design: [SAD section 3.1](SAD.md))
| # | Task | Input → output | Done when | Status |
|---|---|---|---|---|
| 2.0 | **Ground truth.** Compute the expected answers for T1–T4, and the data side of B1–B4, locally from `data/` with Python, independently of Databricks | CSVs → `larkmoor-lab/tests/eval/expected_answers.json` | Every number has the script that produced it. It is used to check 2.2a and 2.2b. | ✅ 2026-12-06: PR #7 merged; 13 answers (D1–D4, T1–T4, B1–B4, X1) reviewed |
| 2.1 | **Bronze tables.** A Lakeflow pipeline (SQL, serverless) with 5 materialized views reading the CSVs via `read_files` with explicit types. CI runs the pipeline after the upload. | `raw/tables/*.csv` → `bronze_sales`, `bronze_products`, `bronze_stores`, `bronze_promotions`, `bronze_distributors` | Row counts equal the CSVs (165,984 / 40 / 60 / 134 / 6); column types are correct | ✅ 2026-12-06: PR #8 merged; first pipeline run COMPLETED; all 5 row counts OK; FY2025 net $40,868,028.17 = 2.0 ground truth; types as declared |
| 2.2a | **Gold: sales and products.** `gold_sales_enriched` (joins + fiscal calendar), `gold_revenue_by_period`, `gold_products`. Spec: [gold-tables.md](gold-tables.md) §4.1–4.3 | bronze → gold | Row count of enriched sales = bronze sales; no null category, region or distributor; the net revenue total is unchanged; T1–T4 match 2.0 | ✅ 2026-12-06: PR #10 merged; deployed tables pass dq_gold_checks; T1–T4, B2 match 2.0; all 55 columns commented |
| 2.2b | **Gold: promotions and distributors.** `gold_promotions_enriched` (category, duration, start quarter, overlaps, promo actuals) and `gold_distributor_quarterly_volume`. Spec: [gold-tables.md](gold-tables.md) §4.4–4.5 | bronze + `gold_sales_enriched` → gold | 134 promotions; durations and overlaps match 2.0; Northline Q2 FY2026 volume matches 2.0 (including Online North) | ✅ 2026-12-06: PR #11 merged; 11 of 11 dq_gold_checks pass; 134 promotions (20 in Q2 FY2026, 0 overlaps); D01 Q2 FY2026 = 2,393,649.38 incl. 966,619.31 online, matches 2.0; 90 of 90 gold columns commented |
| 2.2c | **Ontology + metric view** ([ADR-0004](adr/0004-ontology-layer.md), [SAD 3.1a](SAD.md)). Draft `ontology/larkmoor.yaml` (aliases, relationships, metrics, fiscal periods, rule → document **pointers only**, out of scope) for my review. The pipeline builds the `ont_*` tables, with product, store, distributor and promotion entities from bronze. A bundle job (run by CI) creates the UC metric view `mv_sales_metrics`. Built in stages: synonyms + rule map → metrics + metric view. | YAML + bronze/gold → `ont_entities`, `ont_synonyms`, `ont_relationships`, `ont_metrics`, `ont_rule_references`, `mv_sales_metrics` | Every SKU, store and distributor has an entity; no alias maps to two entities; metric view net revenue = gold; T1/T2 via the metric view match 2.0. If metric views are rejected: fall back to gold + Genie instructions and record it in ADR-0004 | ✅ 2026-12-06: stage 1 PR #12 (ontology tables, O1–O7 pass); stage 2 PR #13 + fix #14 (metric view as a serverless Python task: the deploy SP has no Databricks SQL access). `mv_sales_metrics` net revenue 74,249,713.67 = gold; T1 11,562,551.25 and T2 South 15,697,931.17 via the view match 2.0; v1.1 display names and synonyms stored |

**2b. Documents**, as the brief requires (section 4 item 2, section 5 "Document processing"): *parse all 10 PDFs with `ai_parse_document`, keep a chunk table in your schema, and index it with Databricks AI Search using a Databricks-hosted embedding model.*
| # | Task | Input → output | Done when | Status |
|---|---|---|---|---|
| 2.3 | **Parse PDFs** with `ai_parse_document`, including the scanned doc 08 (OCR checked in 1.2) | `raw/pdfs/*.pdf` → `docs_parsed` | 10 rows, no `error_status`, page counts match the PDFs | ✅ 2026-12-07: PR #15 merged; live docs_parsed has 10 rows, P1–P5 pass, page counts match, no errors, doc 08 OCR 1,864 chars; all columns commented |
| 2.4 | **Chunk** into page-aware chunks that keep `doc_title` and `page`, and keep tables whole. **Tag each chunk with the ontology entities it mentions** (`entity_ids`, `categories`) | `docs_parsed` → `docs_chunks` (Change Data Feed on) | Every document has chunks; doc 08 is not empty; no chunk crosses a page; every rule pointer in `ont_rule_references` resolves to an existing doc and page; doc 07's product chunks carry their SKUs | ✅ 2026-12-07: PR #16 merged; docs_chunks_job ran in CI; 19 chunks over 10 docs, C1–C7 pass, change data feed on, 16/16 columns commented. Known tag noise to fix in 2.5: ambiguous term "peanut butter" inside "Peanut Butter Granola Bars" also tags LM-SS-04/05 on DOC-07 p.2 |
| 2.5 | **AI Search index**: Delta Sync on `docs_chunks` with `databricks-gte-large-en`, on endpoint `vs-as1063`, with `doc_id` and `entity_ids` filterable | `docs_chunks` → index | Index ONLINE; D1–D4 return the right document and page in the top 3 | ✅ 2026-12-07: PR #17 merged; CI run 47692841339 green. Index ONLINE_NO_PENDING_UPDATE with 19 rows; sync picked up the re-tagged DOC-07 p.2 chunk (no LM-SS tags now). D1, D3, D4 rank 1st; D2 (DOC-07 p.1) ranks 2nd behind DOC-10 p.2, so watch it in 3.1. Rechecked with the developer login: SELECT grant works, `doc_id` filter works |

**2c. Agents**
| # | Task | Input → output | Done when | Status |
|---|---|---|---|---|
| 2.6 | **Genie Agent** over the gold tables **and the metric view**, with table and column descriptions, **ontology synonyms** and about 8 example SQL queries (quarters, regions, rebate volume, breaches). Connect the Databricks managed MCP servers to Claude Code (deferred from 1.1). | gold tables → Genie space | T1–T4 asked in plain English match 2.0, **also when phrased with aliases** ("Northline", "sea salt chips"); Genie API callable by the service principal | ✅ 2026-12-10: PR #18 + fix #19 (the index was recreated on every deploy because the API does not return `columns_to_sync`). Space "Larkmoor sales (as1063)" `01f1f258300f154086788c91a56e5fe9` created by the deploy SP after an admin granted Databricks SQL access and warehouse CAN USE. CI run 47862168997: all 9 questions (T1–T4 as written and with aliases, Northline rebate volume) match 2.0, asked as the SP; rechecked with my login. **Not done:** managed MCP servers, which are not enabled in the workspace ("Public Preview ... not enabled"); moved to 2.9, see N3 |
| 2.7 | **Shared `larkmoor_tools` package**: the two abilities both apps need, document search and asking Genie, written and tested once. CI's retrieval and Genie checks switch to it. [Details](#task-details-27-29) | index + Genie space → `src/larkmoor_tools/` | Unit tests pass with mocked clients (no network); live: D1 returns DOC-02 p.2 and T1 returns 11,562,551.25 through the package; CI checks run on the package | ✅ 2026-12-10: PR #22 merged; CI run 48467441099 green. Both checks ran through the package as the deploy SP: D1–D4 in the top 3 with hybrid search, 9/9 Genie answers match 2.0. 15 unit tests + 1 live test |
| 2.8 | **Chatbot** `chat-as1063` from the Databricks agent app template (MLflow `ResponsesAgent`, hosted Claude): exactly 2 tools over 2.7, a system prompt with routing, citation and decline rules **plus the compact ontology generated from the YAML**, MLflow tracing, deployed by the bundle with its own service principal. [Details](#task-details-27-29) | 2.7 tools + Claude endpoint → `/responses` + chat UI | All 12 example questions answered correctly with the right sources and X1 declined, asked through `/responses` by a CI check after deploy | ✅ 2026-12-10: PR #23 merged; CI run 48502578901 green. Deployed app `chat-as1063` (https://chat-as1063-7405606500222207.7.azure.databricksapps.com) answered **13/13** through `/responses` (docs 3–7 s, tables 19–22 s, both 27–32 s, X1 2 s); the app's own SP queried Genie without extra entitlements. Rechecked B2 and X1 with my login; 15 traces in experiment `chat-as1063-traces`. To tune in 3.3: T2/T4 just over 20 s; T2 runs an unneeded document search |
| 2.9 | **MCP server** `mcp-as1063` (Python `mcp` SDK, streamable HTTP, Databricks App) with `search_documents` and `query_sales` over 2.7. Connect it from Claude Code with a project `.mcp.json` (no token in Git). This also replaces the Databricks managed MCP servers deferred from 1.1 and 2.6 (N3). [Details](#task-details-27-29) | tools → MCP app | Both tools callable from Claude Code | ✅ 2026-12-10: PR #24 merged; CI run 48561023913 green. Deployed `mcp-as1063` listed exactly the two tools; D1 (1.2 s) and T1 (14.6 s) correct, as the deploy SP. Rechecked with my login, and with a bearer token from `databricks auth token` sent to the `.mcp.json` URL, as Claude Code does (200, both tools listed; no token → 302 to sign-in). Calling a tool from an interactive Claude Code session is my step, and the demo moment (4.11) |

#### Task details (2.7-2.9)

The brief asks for two ways in (a chatbot and an MCP server) to the same two abilities: search the documents and ask Genie about the tables. **2.7** builds the abilities once, **2.8** and **2.9** are thin apps on top. Keeping 2.7 separate means a failing chatbot answer can be traced to the agent or to the tools, and fixes are made in one place.

```
              larkmoor_tools (2.7)
       search documents  ·  ask Genie  ·  tested once
            /                               \
 chat-as1063 (2.8)                       mcp-as1063 (2.9)
 prompt + agent loop + chat UI           MCP tools for Claude Code
```

**2.7 Shared `larkmoor_tools` package**
- **Where:** `src/larkmoor_tools/` with its own `pyproject.toml`. How each app gets it (a wheel built in CI and referenced from the app's `requirements.txt`, or the package copied into each app's source folder) is decided and recorded in this task.
- **Configuration:** index name, Genie space id, catalog and schema come from environment variables set by the bundle, never hard-coded. Auth is the Databricks SDK default: the app's service principal in an app, the deploy service principal in CI, my `larkmoor` profile locally.
- **`search_documents(query, k=5, doc_id=None)`:** queries `docs_chunks_index` (filter on `doc_id` when given) and returns chunks with `chunk_id`, `doc_id`, `doc_title`, `page`, `section`, `text` and score, plus a ready citation string `Doc title (DOC-xx), p. N`. Compare plain and hybrid search on D1-D4 and keep the better one (D2 ranks 2nd today).
- **`ask_genie(question, conversation_id=None)`:** starts or continues a Genie conversation, polls until done with a timeout, retries on rate limits, and returns Genie's text, the SQL it ran, column names, rows (capped, e.g. 50, with the total count), the tables used and the conversation id. Failures (Genie error, timeout, no query) come back as a result with a status, not an exception, so the agent can say what went wrong.
- **Reuse:** `scripts/check_retrieval.py` and `scripts/check_genie.py` call the package, so every deploy exercises it.
- **Tests:** unit tests with a mocked SDK client: response parsing, filters, the poll states (completed, failed, timeout), rate-limit retry, row cap and empty results. A few live tests, marked and skipped by default, run against the real index and space.

**2.8 Chatbot `chat-as1063`**
- **Template:** the Databricks agent app template (MLflow `ResponsesAgent` behind the MLflow agent server), in `src/chat_app/`, deployed by the bundle as the app `chat-as1063`.
- **Model:** `databricks-claude-sonnet-5-5` (SAD section 2), set by an environment variable so Opus can be tried in 3.3; temperature 0.
- **Exactly 2 tools:** `search_documents` and `ask_genie`, thin wrappers over 2.7 with clear descriptions and parameter schemas. A limit on tool calls per question (e.g. 6) stops loops.
- **System prompt**, generated from the ontology by a script into a committed file, with a test that it is up to date (like the metric view and the Genie space):
  1. classify the question as documents, tables or both;
  2. for "both", get the rule or threshold from the documents first, then ask Genie with the threshold written in (ADR-0001);
  3. cite every fact as `[Doc title, p. N]` or `[table: gold_...]`;
  4. if neither tool gives evidence, say "I don't have that information" and never use general knowledge;
  5. the compact ontology: aliases and ambiguous terms, metric meanings, the fiscal rule, rule-to-document pointers (`ont_rule_references`) and the out-of-scope list. Kept to a few thousand tokens.
- **App identity and grants (bundle):** the app's service principal gets CAN QUERY on the Claude endpoint, CAN RUN on the Genie space, CAN USE on the SQL warehouse and SELECT on the index. These are the app's own permissions, as the brief requires.
- **Tracing:** MLflow tracing on, so every tool call (search query and chunks returned, Genie question and SQL) can be read in 3.2-3.3.
- **Check:** `scripts/check_chat.py` runs in CI after deploy. It asks the 12 example questions and X1 through `/responses` and checks the expected numbers, the cited document and page (or table), and the decline. Latency is recorded against the PRD targets (under 20 s single-source, under 45 s multi-source).

**2.9 MCP server `mcp-as1063`**
- **Server:** Python `mcp` SDK (FastMCP) with streamable HTTP, in `src/mcp_app/`, deployed by the bundle as the app `mcp-as1063`. It is reached through workspace OAuth, like any Databricks App.
- **Tools:**
  - `search_documents(query, k=5, doc_id=None)`: chunks with citations, from 2.7.
  - `query_sales(question)`: Genie's answer, its SQL and the rows, from 2.7.

  The optional read-only `run_sql` (SAD 3.4) is left for later.
- **Grants:** the app's service principal gets the same data grants as the chatbot, except the Claude endpoint (the MCP server calls no LLM).
- **Claude Code:** a project `.mcp.json` pointing at `https://<app url>/mcp`, with the token from an environment variable (`databricks auth token -p larkmoor`), never in Git. This is the "MCP tool called from Claude Code" moment in the demo video (4.11).
- **Tests and check:** unit tests that both tools are registered with the right schemas and call 2.7 (mocked). In CI after deploy, `scripts/check_mcp.py` lists the tools and calls each once, for example with D1 and T1. The same check becomes part of the smoke test in 3.6.

**M2: End-to-end slice.** All 12 example questions plus the decline case can be asked through `/responses` and the MCP server, both deployed by CI. ✅ Reached 2026-12-10: 13/13 through the deployed chatbot (CI run 48502578901), MCP server deployed and checked (CI run 48561023913).

### Phase 3: Quality, dashboard and access (week 3)
Once the end-to-end slice works, make the answers correct and reliable on questions the reviewers have not shown us, then add the dashboard and reviewer access.

| # | Task | Output | Status |
|---|---|---|---|
| 3.1 | **Extended evaluation set.** About 30 questions with verified expected answers: ~8 from documents, ~8 from tables, ~8 from both (variants of B1–B4, e.g. breaches in another quarter, another distributor's rebate, another allergen) and ~5 that should be declined (competitors, forecasts, dates after Sep 2026), **plus ~8 alias and paraphrase variants** ("Northline's rebate last quarter", "the sea salt chips in the West") to measure the ontology. Work out the expected answers independently, with SQL or pandas for numbers and the PDF text for documents. | `tests/eval/eval_set.json` | 🔄 2026-12-14: 39 questions in `tests/eval/eval_set.json` (9 documents, 8 tables, 8 both, 6 declines = one per out-of-scope topic, 8 alias and ambiguous-term variants), generated by `tests/eval/compute_eval_set.py` from the CSVs (exact decimals) and the PDF text (each document answer carries its quote; a test finds it in the PDF). Doc 05 and doc 06 figures agree with the data. Found for 3.3: the ontology lists margins as out of scope, but doc 05 states the Q3 gross margin (ED8 checks it is answered). Every numeric answer recomputed a second way with SQL over the CSVs (SQLite, `tests/eval/test_eval_set_sql.py`): all agree, and two planted errors were caught. Still to do when workspace access returns (it is temporarily off): the same queries on the deployed gold tables |
| 3.2 | **Score with MLflow, with tracing on.** Run the set through the chatbot with MLflow GenAI evaluate. Score each answer on correctness (numbers exact), citation (right document and page, or table) and decline behaviour. Tracing records every tool call (search query and chunks returned, Genie question and SQL). **Score twice, with and without the ontology** (prompt section, synonyms, chunk filters), to measure its accuracy gain for ADR-0004 and the demo. | Scored runs in MLflow; traces per question | ⏳ |
| 3.3 | **Tuning loop.** Run, read the failing traces, fix the cause, run again. Each fix goes where the trace points: search failures → chunk size, overlap, `k`, hybrid search, keeping tables in one chunk; wrong SQL → Genie instructions, column descriptions, example SQL; wrong figures → gold table logic; skipped step, missing citation or guessing → system prompt. Log the notable fixes and AI overrides in the methodology workbook's Decision Log. | Eval scores trending to target; Decision Log entries | ⏳ |
| 3.4 | **AI/BI dashboard** on the gold tables. Page 1, net revenue: KPI tiles, quarterly trend, region × category breakdown. Page 2, promotions: count, discount spend, promo share of revenue by category, promotion list. Filters: region, category, quarter. Exported as `.lvdash.json` and deployed by the bundle. | Live dashboard deployed by CI | 🔄 2026-12-14, local only (workspace access temporarily off): generated `src/dashboard/larkmoor_sales.lvdash.json` (2 pages, global filters region/category/quarter), `resources/dashboard.yml`, post-deploy check `scripts/check_dashboard.py` in CI, 11 offline tests. Not yet deployed or seen rendered: the widget JSON follows two Databricks exports but was written without the UI |
| 3.5 | **Reviewer access.** In the bundle, give `ai-native-reviewers` CAN USE on `chat-<id>` and `mcp-<id>`, and access to the Genie Agent and the dashboard. Every deploy re-applies the grants. | Grants in `resources/` | ✅ 2026-12-15: CAN_USE on both apps, CAN_RUN on the Genie space and the dashboard, USE_SCHEMA + SELECT on `as1063` (read-only); checked by `tests/test_reviewer_access.py`. Assumes the group already has USE CATALOG on `ai_workshop` (catalog grants are outside this project's schema). |
| 3.6 | **Post-deploy smoke test in CI.** After every deploy, send 2–3 known questions to `chat-<id>/responses` (checking the answer and the citation) and call each MCP tool once. A failure turns the pipeline red. | Post-deploy checks in `.github/workflows/ci.yml` | 🔄 Mostly covered by the checks added in each task: every deploy already asks the 12 examples and X1 through `/responses` (2.8), calls both MCP tools (2.9) and checks retrieval, Genie and the dashboard totals. Left: decide whether to keep the full 13-question check on every deploy or trim it to 2–3 questions for speed |

**M3: Feature complete** (not reached; waits for workspace access). 12/12 on the brief's examples, at least 85% on the extended set, 100% correct declines. The dashboard is live with filters, the reviewers have access, and every deploy ends with a passing smoke test.

### Phase 4: Deliverables and submission (week 4)
Each item below is something that must exist at submission. Some are started earlier; week 4 is when they are finished and checked.

**Documents** (brief §9)
| # | Deliverable | What it must contain | Location | Status |
|---|---|---|---|---|
| 4.1 | README | How to set up, deploy and use the product, for an engineer who has never seen it. Tested with a dry run. | `README.md` | 🔄 2026-12-14: `README.md` written (what it is, how it works, layout, set up incl. secrets and deploying under another ID, deploy steps, use, develop, generated files, troubleshooting, documents). Dry run from a fresh clone with Python 3.11: install, ruff, 165 tests and all generator checks pass; it found that `.venv/` and caches were not ignored (fixed). Workspace steps (sign-in, using the apps) not dry-run while access is off |
| 4.2 | PRD | Users, their questions, scope, out of scope, success measures | `docs/PRD.md` | ✅ 2026-12-14: v1.0. Updated to the build (app names, Genie for leadership, testing and security requirements, 39-question eval set); decline rule clarified (margins are answered when doc 05 states them); new section 10 maps every requirement to its status and evidence; two open questions added (GitHub acceptance, workspace access). Local only |
| 4.3 | SAD | Components, data flow, security, cost, how it would run at production scale on AWS, Azure or GCP. **Include the pipeline refresh strategy for production (see "Notes for finalising the SAD" below).** | `docs/SAD.md` | ✅ 2026-12-14: v1.0, describes the system as built. Stack, diagram (ontology, metric view, Genie as a surface), layout and security rewritten from the code; cost per component; section 7 adds data refresh (N1), document refresh (N2), MCP access (N3) and a workshop-vs-production table; new section 8, known limitations. Local only |
| 4.4 | Project plan | The plan followed, its milestones and what changed | `docs/project-plan.md` | ✅ 2026-12-14: milestones dated, status line added, 3.6 corrected (GitHub, mostly covered), risks and change log brought up to date. Kept live until submission. Local only |
| 4.5 | ADRs (at least 1) | A decision with real options weighed | `docs/adr/` | ✅ 2026-12-14: ADR-0001 accepted with an Outcome section (evidence from CI); outcomes added to ADR-0003 and ADR-0004 (margins conflict, metric view as a Python task, gain still to measure); new [ADR-0005](adr/0005-own-mcp-server-for-claude-code.md) (own MCP server, not the managed ones) and [ADR-0006](adr/0006-configuration-generated-as-code.md) (configuration generated from committed sources). Local only |
| 4.6 | Kickoff deck (.pptx) | 8–12 slides for Larkmoor leadership: problem, proposed product, architecture, plan, risks. Made with AI. **Drafted in week 2** from the PRD and SAD, finalised in week 4. | `docs/kickoff-deck/kickoff-deck.pptx` (source: `build.py` in that folder) | ✅ 2026-12-14: 8 slides in the quiet neutral theme, one visual each: cover, problem (figures and today's manual steps), product (four ways in, one foundation), ontology (everyday words to exact terms), architecture (Databricks product marks), proof (13/13, answer times against targets, the Northline rebate traced), plan (dated gantt and milestones), risks (likelihood × impact grid, three decisions). Every figure from the PRD, SAD, plan or ground truth. Deck gates pass; every slide rendered and read. Local only |

**Submission items** (brief §11)
| # | Deliverable | What it must contain | Status |
|---|---|---|---|
| 4.7 | GitHub repo (replaces the brief's GitLab project, ADR-0003) | Code, docs and pipeline history. Reviewers given read access. **Confirm with the organisers that GitHub is accepted.** | ⏳ |
| 4.8 | Chatbot app URL | `chat-<id>` running; reviewers have CAN USE | ✅ access granted in 3.5; URL goes in the form |
| 4.9 | MCP server app URL | `mcp-<id>` running; reviewers have CAN USE | ✅ access granted in 3.5; URL goes in the form |
| 4.10 | Dashboard and Genie Agent links | Shared with the reviewer group | ✅ access granted in 3.5; URL goes in the form |
| 4.11 | Demo video (8–12 min) | Architecture; live question → answer, including one that needs both documents and tables; dashboard; MCP tool called from Claude Code; CI pipeline (GitHub Actions) deploying; one moment where I corrected or overrode the AI; what I would build next | ⏳ |
| 4.12 | Methodology workbook (.xlsx) | From `Methodology-Template.xlsx`: Time Log, Tool Usage Summary, Decision Log. **Updated daily from week 1**, not written at the end. File: `docs/Methodology-Workbook.xlsx` (the single workbook; the root template stays blank). Add rows only with `scripts/methodology_log.py` (append-only). | ✅ started 2026-12-05 |
| 4.13 | Submission form | Every link and file above submitted by the end of week 4 after the workshop day | ⏳ |

**M4: Submitted.** Everything stays deployed until results are announced (brief §7).

## Notes for finalising the SAD (task 4.3)
Points decided during the build that the SAD's production-scale section (section 7) must cover. **Done 2026-12-14:** N1–N3 are now SAD sections 7.1–7.3; this table is kept as the record.

| # | Topic | Workshop (now) | Production on AWS, Azure or GCP | Why it differs |
|---|---|---|---|---|
| N1 | **Pipeline refresh** (recorded 2026-12-06, after task 2.1) | Triggered mode, run **only by the CI deploy** on each merge to `main`. Bronze/gold are **materialized views** recomputed from the CSVs every run (under a minute, serverless, billed only while running). | **Scheduled** (a bundle job with a cron trigger, e.g. daily) or **file-arrival** triggers, with **streaming tables** (Auto Loader) so only **new** data is processed. Gold stays as materialized views, refreshed incrementally. Continuous mode only if near-real-time is needed (always-on, expensive). | The workshop data is static and versioned in Git, so a timer would rebuild identical tables for nothing. Production data arrives continually, and full recomputes would not scale. |
| N2 | **Document parsing** (recorded 2026-12-07, task 2.3) | `docs_parsed` is already a **streaming table**: each PDF is parsed once by `ai_parse_document`, and re-uploads of unchanged files are ignored. A changed PDF with the same name needs a full refresh. | Same pattern; for documents that are revised in place, set `cloudFiles.allowOverwrites` and keep the latest version per file (or version the file names) so updates are re-parsed. | Parsing costs per page; static PDFs should not be parsed on every deploy. |
| N3 | **MCP for Claude Code** (recorded 2026-12-10, task 2.6) | The Databricks **managed MCP servers** (Genie, Vector Search, SQL at `/api/2.0/mcp/...`) are **not enabled** in this workspace: every call returns `NOT_FOUND: Databricks managed MCP servers are not enabled. Please ensure that Public Preview for this feature is enabled.` Claude Code works through the Databricks CLI instead. **For later:** (1) in 2.9, connect Claude Code to our own app `mcp-as1063` (`search_documents`, `query_sales`), which does not need the preview; (2) if an admin enables "Managed MCP servers" on the workspace Previews page, add a project `.mcp.json` with `genie/01f1f258300f154086788c91a56e5fe9` and `vector-search/ai_workshop/as1063`, token from an environment variable (`databricks auth token -p larkmoor`), never in Git. | Managed MCP servers, or a custom MCP app on Databricks Apps behind workspace OAuth, depending on what the platform team enables; tools scoped per app service principal. | The brief needs an MCP server we build (2.9) either way; the managed servers were only a development convenience. **Resolved 2026-12-10 (task 2.9):** Claude Code connects to `mcp-as1063` through `.mcp.json`; option (2) stays optional. |

## Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Genie produces wrong SQL for cross-source questions | Med | High | Gold views pre-compute facts (ADR-0001). Example SQL in Genie. Eval set. |
| The scanned PDF (08) parses poorly | Low–Med | Med | Check its parsed text early. Test D3. |
| Retrieval misses a product in the allergen list (B2) | Med | High | Keep the catalog's tables in whole chunks, use higher `k`, test B2 variants. |
| App service principal lacks grants (Genie, endpoints) | High | High | Declare grants in the bundle. Smoke test after deploy. Task 2.8: the app's resources and the schema grant are in the bundle. Resolved 2026-12-10: the app's service principal queried Genie and the index with the bundle grants alone (13/13 in CI). |
| **Deploy service principal has no "Databricks SQL access" entitlement** (found 2026-12-06: creating a SQL-warehouse job failed with 403). Likely to block bundle-deployed **Genie space (2.6)** and **dashboard (3.4)**. **Resolved 2026-12-10:** an admin granted the entitlement and warehouse CAN USE; the SP created and queried the Genie space | Closed | High | Metric view job switched to a serverless Python task. Ask a workshop admin to grant the entitlement to `sp-ai-workspace-deploy` before 2.6; fallback: create Genie/dashboard via API as the SP if allowed, else document the gap. |
| Local Claude Code ↔ Databricks connection blocked (SSO, network, MCP servers not enabled) | **Happened** (2026-12-10: managed MCP servers not enabled) | Med | CLI + SSO work (task 1.1), so development is unaffected: Claude Code uses the CLI, the SQL Statement API, the Genie and Vector Search APIs. Claude Code connects to our own MCP app in 2.9; managed servers optional if an admin enables the preview (N3). Closed 2026-12-10: `mcp-as1063` deployed and reachable with a workspace OAuth token. |
| Local session used to deploy by accident | Low | High | Deploy rule in 1.1. Local profile kept to validate and read-only use. |
| CI credentials or runner delayed | Med | High | Ask CloudOps on day 1. Build locally with `bundle validate` meanwhile, but do not deploy by hand. |
| Vector search endpoint provisioning is slow or limited | Med | Med | Create it in week 1. Reuse it across redeploys. |
| UC metric views not supported in the workspace or by the deploy service principal | Med | Med | Detected in 2.2c by the first CI run; fall back to gold columns + Genie instructions (ADR-0004) |
| Ontology aliases go stale or clash | Low | Med | Product, store and distributor entities are generated from bronze; CI tests for duplicate aliases and broken rule pointers |
| Scope creep from the optional extras | Med | Med | Optional extras only after M3. |
| **Workspace access lost** during the build | **Happened** 2026-12-14 | High | Work that needs no workspace continues locally and is committed without pushing (3.1, 3.4, 4.1–4.5), each on its own stacked branch, so it can be pushed and merged in order. Deploy-dependent items (3.2, 3.5, deploy checks of 3.1 and 3.4, 4.7–4.11) wait. If access is not back by week 4, ask the organisers for an extension or another workspace |
| Organisers do not accept GitHub instead of GitLab | Low–Med | High | Ask before submission (4.7). The bundle and tests move unchanged; only `ci.yml` would be rewritten as `.gitlab-ci.yml` (ADR-0003) |
| Dashboard JSON written without the UI fails to render | Med | Med | Generator follows two Databricks exports; `bundle validate` passes; the first deploy and `check_dashboard.py` are the real test (ADR-0006) |

## Change log
| Date | Change | Why |
|---|---|---|
| 2026-12-04 | Initial plan, PRD, SAD and ADR-0001 drafted | Phase 0 |
| 2026-12-04 | Added task 1.1: connect Claude Code to the Databricks workspace. Phase 1 turned into a task table. | Claude Code needs direct workspace access to build and inspect the agent and artifacts. This was not planned before. |
| 2026-12-04 | Split the work into Phase 1 (setup and configuration only) and Phase 2 (tables, PDF parsing and agents). PDF parsing moved from week 1 to Phase 2, with the brief's requirement quoted. | Finish all configuration first, then build. Parsing must run in Databricks (`ai_parse_document`, chunk table in my schema, AI Search), so it depends on Phase 1. |
| 2026-12-04 | Phase 3 rewritten as a task table (3.1–3.6). Evaluation, scoring and tuning are now separate tasks. The smoke test is its own task. | The Phase 3 bullets were not specific enough to act on. |
| 2026-12-04 | Phase 4 rewritten as a list of deliverables mapped to brief §9 and §11. Added GitLab Reporter access for reviewers. Kickoff deck drafting moved to week 2. Methodology workbook updated daily. | Checking the plan against the brief found a missing submission item (Reporter access) and two items placed too late. |
| 2026-12-05 | Catalog changed to `ai_workshop`; schema `as1063` created by the bundle. Added task 1.5 (CI uploads the source data to the `raw` volume, plus a contract check). Phase 2 paths updated. | The workspace check showed there is no shared source volume and the catalog name differs from the brief. Upload method decided in ADR-0002. |
| 2026-12-05 | GitLab replaced by the existing GitHub repo and GitHub Actions. Task 1.3 and deliverable 4.7 updated. | User decision (ADR-0003). The repo already holds the data and Claude Code has access. Organisers to confirm GitHub is acceptable for assessment. |
| 2026-12-05 | Phase 2 rewritten: one task at a time (one PR each, review stop between tasks), and a "done when" check per task. Added 2.0 (ground truth) and split gold into 2.2a (sales, products) and 2.2b (promotions, distributors). Gold lineage written into SAD section 3.1. | I want to understand and review each step, especially how gold tables come from bronze, before building on it. |
| 2026-12-06 | Added the ontology layer (ADR-0004): new task 2.2c (ontology tables + UC metric view); entity tagging in 2.4; filters in 2.5; synonyms and metric view in 2.6; compact ontology in the 2.8 prompt; alias questions and a with/without score in 3.1 and 3.2. | Raise accuracy on name, metric and time variations and on finding the right document. User chose pointers only (no rule values), a metric view, and full scope. |
| 2026-12-06 | Added "Notes for finalising the SAD" with N1 (pipeline refresh: deploy-triggered materialized views now; scheduled or file-arrival triggers with streaming tables in production), linked from deliverable 4.3. | Keep the production-scale reasoning from the task 2.1 review so the SAD covers it at submission. |
| 2026-12-10 | Task 2.6 closed without the managed MCP servers (not enabled in the workspace). Claude Code MCP connection moved to 2.9 (our own `mcp-as1063`); note N3 added; SP SQL entitlement risk closed. | User decision: close 2.6 now rather than wait for an admin to enable the preview. |
| 2026-12-10 | Tasks 2.7–2.9 detailed (package API, chatbot prompt, model, grants and CI check, MCP tools and Claude Code connection); risk row fixed: the dashboard is task 3.4, not 2.9. | User asked for more detail on why 2.7–2.9 exist and what each contains. |
| 2026-12-10 | Claude Code launcher `scripts/claude_mcp.sh` and guide `docs/claude-code-mcp.md` added (PR #25). | User asked how to call the MCP server from Claude Code. |
| 2026-12-14 | Workspace access temporarily off. 3.1 (eval set, 39 questions) and 3.4 (dashboard) finished locally and committed, not pushed. Phase 4 documents started before Phase 3 closed. | User decision: keep making progress on work that does not need the workspace, and return to Phase 3 when access is back. |
| 2026-12-14 | Removed `helloworld/` (an unrelated tic-tac-toe page) from the repo. | User decision: not part of this project. |
| 2026-12-14 | 4.1 README written and dry-run. 4.2–4.5 reviewed against the build and finalised: PRD and SAD v1.0, ADR-0001 accepted, new ADR-0005 (own MCP server) and ADR-0006 (configuration generated as code). Task 3.6 found mostly done by the per-task deploy checks. | User asked for a review of 4.2–4.5 and accepted the recommended changes. |
| 2026-12-14 | Kickoff deck (4.6) not drafted in week 2 as planned; moved after the documents, so it is built from the final PRD and SAD. | The build took priority in week 2. |
| 2026-12-15 | CI service principal replaced. The existing resources were bound to the new principal (PR #34), and the apps and the Genie space were recreated (new space ID). PRs #26–#35 merged and deployed. 3.1 cross-check passed against the deployed gold tables (9 of 9). | Admin deleted the old principal; user chose to adopt the existing resources (option B) over a fresh deploy. |
