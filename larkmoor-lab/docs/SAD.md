# Solution architecture document: Larkmoor sales assistant

| | |
|---|---|
| Status | Draft v0.1 |
| Related | [PRD](PRD.md), [Project plan](project-plan.md), [ADR-0001](adr/0001-cross-source-questions.md), [ADR-0002](adr/0002-source-data-delivery.md), [ADR-0003](adr/0003-github-instead-of-gitlab.md), [ADR-0004](adr/0004-ontology-layer.md) |

## 1. Context

The product has 3 user-facing surfaces: a chatbot, an MCP server and a dashboard. All 3 sit on one Databricks data foundation, and one GitHub Actions pipeline deploys everything (the brief says GitLab; see [ADR-0003](adr/0003-github-instead-of-gitlab.md)). The workshop fixes most of the stack (brief, section 5), so the real design choices are in data modelling, chunking, the agent's prompt and tool contract, and testing.

## 2. Tech stack

| Layer | Choice | Why / notes |
|---|---|---|
| Storage and governance | Unity Catalog: catalog **`ai_workshop`**, schema **`as1063`** (created by the bundle); managed volume `ai_workshop.as1063.raw` for source files | Mandated: Unity Catalog, writes only to my schema. The workspace has no shared source volume, so the data comes from Git ([ADR-0002](adr/0002-source-data-delivery.md)). |
| Source data delivery | `data/` committed to Git → CI uploads it with `databricks fs cp` to `/Volumes/ai_workshop/as1063/raw/{tables,pdfs}` → data contract check (file count, row counts) | Reproducible, with no manual upload. The path is the bundle variable `source_volume_path`. |
| Ingestion and transforms | **Lakeflow Declarative Pipeline** (serverless, SQL) | Mandated. Bronze = raw CSV via `read_files`, gold = materialized views. No silver layer is needed because the data is clean. |
| Document parsing | `ai_parse_document` (SQL AI function) | Mandated. Handles the scanned PDF (08) through its built-in OCR. |
| Chunking | SQL plus a small Python UDF, page-aware, about 500–800 tokens with overlap | Each chunk keeps `doc_id`, `doc_title` and `page` for citations. |
| Vector search | **Databricks AI Search**, Delta Sync index on the chunk table, `databricks-gte-large-en` (or `databricks-bge-large-en`) embeddings, hybrid search | Mandated. Hybrid search helps with exact terms like SKUs and "Class I". |
| Structured Q&A | **Genie Agent** (Genie space) over the gold tables | Mandated. Table and column comments, plus example SQL for the tricky definitions. |
| LLM | Databricks-hosted Claude (`databricks-claude-sonnet-*`, confirmed in week 1) | Mandated: hosted Claude. Sonnet balances latency and tool-use quality. |
| Agent framework | Databricks **agent app template**: MLflow `ResponsesAgent`, MLflow agent server, `databricks-openai` / `databricks-langchain` tools (`VectorSearchRetrieverTool`, Genie) | Mandated. Serves `POST /responses` plus a chat UI. |
| Chat app | Databricks App `chat-<id>` | Runs as the app's service principal (per the brief). |
| MCP server | Databricks App `mcp-<id>`, Python `mcp` SDK (FastMCP, streamable HTTP) | Tools: `search_documents`, `query_sales` (Genie) and optionally `run_sql` (read-only, whitelisted gold tables). |
| Dashboard | AI/BI (Lakeview) dashboard on the SQL warehouse | Mandated. Versioned as `.lvdash.json` in the bundle. |
| IaC / deploy | **Declarative Automation Bundles** (`databricks.yml`), 1 target | Mandated. Declares the pipeline, jobs, apps, dashboard and permissions. |
| CI/CD | GitHub Actions (`.github/workflows/ci.yml`): `lint → test → validate → deploy (main only): bundle deploy → upload data → contract check → bundle run pipeline + doc ingest → smoke` | Mandated. Authenticates with OAuth M2M through masked CI variables. |
| Tests | `pytest` (unit tests with mocked clients), `sqlfluff` / `ruff`, post-deploy smoke tests against `/responses` | Gate on every push. |
| Evaluation (optional) | MLflow GenAI evaluate plus tracing | Eval set of about 30 questions with expected answers. |
| Language / tooling | Python 3.11, `uv`, Databricks CLI ≥ 0.250 | |

Genie, AI Search and the apps are Databricks-native, so there is nothing to host outside the workspace.

## 3. Architecture

```mermaid
flowchart LR
  subgraph GIT[GitHub repo · data/]
    CSV[5 CSVs]
    PDF[10 PDFs]
  end

  subgraph UC["Unity Catalog · ai_workshop.as1063"]
    direction TB
    RAW[(volume raw/<br/>tables · pdfs)]
    B[bronze_* tables]
    G[gold_* views<br/>sales_enriched · revenue_by_period<br/>promotions_enriched · distributor_quarterly_volume]
    P[docs_parsed]
    C[docs_chunks<br/>doc_id · title · page · text]
  end

  CSV -->|CI upload| RAW
  PDF -->|CI upload| RAW
  RAW -->|Lakeflow pipeline| B --> G
  RAW -->|ai_parse_document job| P --> C
  C -->|Delta Sync| VS[(AI Search index)]
  G --> GN[Genie Agent]
  G --> DB[AI/BI dashboard]

  subgraph APPS[Databricks Apps · service principal]
    CHAT["chat-&lt;id&gt;<br/>ResponsesAgent + Claude"]
    MCP["mcp-&lt;id&gt;<br/>MCP server"]
  end
  VS --> CHAT
  GN --> CHAT
  VS --> MCP
  GN --> MCP

  U1[Commercial user / reviewer] -->|chat UI · POST /responses| CHAT
  U2[Analyst in Claude Code] -->|MCP over HTTPS + OAuth| MCP
  U3[Leadership] --> DB

  GL[GitHub Actions] -->|bundle validate / deploy| UC
  GL --> APPS
  GL --> DB
```

### 3.1 Data layer

Three layers, all in `ai_workshop.as1063`, built by one Lakeflow Declarative Pipeline (SQL, serverless). Every table is a **materialized view**, so each pipeline run recomputes it from its inputs. With about 166k rows that takes seconds, it is idempotent, and it is safe when CI re-uploads the same files.

The full gold creation logic (column derivations, join rules, edge cases, checks and ground-truth queries) is in **[gold-tables.md](gold-tables.md)**. This section is the summary.

```mermaid
flowchart LR
  subgraph RAW["volume raw/tables"]
    s[sales.csv] ; p[products.csv] ; st[stores.csv] ; pr[promotions.csv] ; d[distributors.csv]
  end
  s --> bs[bronze_sales]
  p --> bp[bronze_products]
  st --> bst[bronze_stores]
  pr --> bpr[bronze_promotions]
  d --> bd[bronze_distributors]

  bs & bp & bst & bd --> gse[gold_sales_enriched]
  bp --> gp[gold_products]
  gse --> grp[gold_revenue_by_period]
  gse --> gdv[gold_distributor_quarterly_volume]
  bpr & bp & bs --> gpe[gold_promotions_enriched]
```

**Bronze**: a 1:1 copy of each CSV from `/Volumes/ai_workshop/as1063/raw/tables/` via `read_files`, with explicit column types (dates as `DATE`, money as `DECIMAL(12,2)`, counts as `INT`). No logic. Each bronze table's row count must equal the CSV's.

**Gold**: built from bronze. These are the tables Genie and the dashboard use.

| Gold table | Grain | Built from | How (key logic) | Answers |
|---|---|---|---|---|
| `gold_sales_enriched` | store × sku × week (165,984 rows, same as sales) | `bronze_sales` ⨝ `bronze_products` on `sku` ⨝ `bronze_stores` on `store_id` ⨝ `bronze_distributors` on `distributor_id` | Adds `product_name`, `brand`, `category`, `pack_size`, `list_price_usd`, `store_name`, `retailer`, `region`, `city`, `channel`, `format`, `distributor_id`, `distributor_name`. Calendar from `week_start` (brief: a week counts in the month, quarter and year of its `week_start`; FY = calendar year): `fiscal_year = year(week_start)`, `fiscal_quarter = 'Q' \|\| quarter(week_start) \|\| ' FY' \|\| year(week_start)` (e.g. `Q2 FY2026`), `month_start = date_trunc('month', week_start)`. `is_promo = promo_id IS NOT NULL` | T3, T4, B2 (with the doc 07 allergen list) |
| `gold_revenue_by_period` | fiscal quarter × region × category | `gold_sales_enriched` | `GROUP BY fiscal_year, fiscal_quarter, region, category`, summing `net_revenue_usd`, `gross_revenue_usd`, `discount_usd`, `units`, and promo-only net revenue | T1, T2, dashboard |
| `gold_promotions_enriched` | promotion (134 rows) | `bronze_promotions` ⨝ `bronze_products`, a self-join of promotions, and `bronze_sales` aggregated by `promo_id` | Adds `category` and `product_name`. `duration_days = datediff(end_date, start_date) + 1`, `duration_weeks = duration_days / 7`, `start_fiscal_quarter` from `start_date`. `overlaps_other_promo` + `overlapping_promo_ids`: another promotion with the same `sku` and `region` where `a.start_date <= b.end_date AND b.start_date <= a.end_date`. Sales actuals: `promo_units`, `promo_net_revenue`, `promo_discount_usd` | B1 (with doc 02's limits), dashboard |
| `gold_distributor_quarterly_volume` | distributor × fiscal quarter | `gold_sales_enriched` | `GROUP BY distributor_id, distributor_name, fiscal_quarter` summing `net_revenue_usd` → `qualifying_net_revenue`. Stores carry their distributor, so Larkmoor Online North (ST-058 → D01) counts toward Northline, as doc 04 §4.1 requires | B4 (with doc 04's tiers) |
| `gold_products` | sku (40 rows) | `bronze_products` | Product attributes plus `list_price_usd`; `pack_size` split into `pack_size_value` and `pack_size_unit` | B3 (with doc 03's ceilings) |

These tables store **facts only**. Policy thresholds (max discount, price ceilings, rebate tiers) are **not** hard-coded into them. They stay in the documents and are applied at question time (see [ADR-0001](adr/0001-cross-source-questions.md)). Table and column comments are written in the pipeline SQL so Genie can read them.

**Checks** (pipeline expectations plus tests):
- bronze row counts equal the CSVs
- `gold_sales_enriched` has the same row count as `bronze_sales` (no rows lost or duplicated by the joins)
- every row has a non-null `category`, `region` and `distributor_id`
- the total of `net_revenue_usd` is unchanged from bronze to gold

### 3.1a Ontology and semantic layer ([ADR-0004](adr/0004-ontology-layer.md))

One curated file, `larkmoor-lab/ontology/larkmoor.yaml`, defines Larkmoor's business vocabulary. The pipeline turns it into tables, and every consumer reads the same definitions.

```mermaid
flowchart LR
  Y[ontology/larkmoor.yaml<br/>aliases · relationships · metrics<br/>fiscal periods · rule pointers · out of scope]
  B[bronze tables<br/>products · stores · distributors] --> E[ont_entities]
  Y --> E & S[ont_synonyms] & R[ont_relationships] & M[ont_metrics] & RR[ont_rule_references]
  G[gold_sales_enriched] --> MV[mv_sales_metrics<br/>UC metric view]
  M -.definitions.-> MV
  S & MV --> GN[Genie space]
  S --> CH[chunk entity tags in docs_chunks] --> VS[(AI Search index)]
  RR & S & M --> SP[agent system prompt<br/>compact ontology]
  MV --> DB[dashboard]
```

| Part | Contents | Built how | Used by |
|---|---|---|---|
| `ont_entities` | One row per entity: type (Product, Brand, Category, Store, Retailer, Region, Channel, Distributor, Promotion, Mechanic, FiscalPeriod, Document, PolicyRule), id, canonical name | Product, store, distributor and promotion rows **generated from bronze** (so they cannot drift from the data); the rest from the YAML | Genie, prompt, tests |
| `ont_synonyms` | alias → entity id, e.g. "Northline" → `D01`, "Larkmoor Online North" / "online shop North" → `ST-058`, "sea salt chips 150g" → `LM-SN-01`, "Sauces" → `Sauces & Spreads` | Auto aliases (product name, brand + name, name + pack size) plus curated aliases in the YAML | Genie synonyms and value lookup; chunk tagging |
| `ont_relationships` | Product → Category / Brand; Store → Region / Channel / Distributor; Promotion → Product / Region; PolicyRule → Category or Distributor | From bronze keys and the YAML | Genie instructions, prompt |
| `ont_metrics` | Metric definitions: net revenue (the default meaning of "revenue" and "sales"), gross revenue, discount, units, promo share, distributor qualifying volume (doc 04 §4.1) | YAML | Metric view, Genie instructions, prompt |
| `ont_rule_references` | **Pointers only, no values** ([ADR-0004](adr/0004-ontology-layer.md) decision 2): rule → document, section, page and search hint. E.g. *max promo discount by category → doc 02 §3.1 p.2*, *max promo duration → doc 02 §3.2 p.2*, *one promo at a time → doc 02 §3.3 p.2*, *list price ceiling → doc 03 §2 p.1*, *volume rebate tiers → doc 04 §4.2 p.2*, *allergens → doc 07* | YAML | Agent prompt: search the right document and cite it |
| `ont_fiscal_calendar_rules` (fiscal periods) | FY = calendar year; a week belongs to the month, quarter and year of `week_start`; data runs from 2025-01-06 to the week starting 2026-09-28 ("latest" = Q3 FY2026) | YAML → gold calendar columns | Genie, prompt |
| `ont_out_of_scope` | Competitors, market share, forecasts, costs and margins, data after Sep 2026, rebates for distributors other than Northline (only the D01 agreement is in the library), stock and invoices | YAML | Prompt: decline instead of guessing |
| `mv_sales_metrics` | **UC metric view** over `gold_sales_enriched`: dimensions (fiscal year, quarter and month; region; channel; category; brand; product; distributor; is_promo) and measures (net revenue, gross revenue, discount, units, promo share) | Generated from the YAML (`metrics` + `metric_view` sections) by `scripts/build_metric_view.py` into `src/metric_view/mv_sales_metrics.sql` (metric view YAML v1.1 with display names, comments and synonyms); the bundle job `metric_view_job` runs it as a serverless Python task (`spark.sql`, then checks the view's net revenue equals gold) and CI starts it after the pipeline. Not a SQL-warehouse task: the deploy service principal has no Databricks SQL access entitlement (bundles have no metric view resource). Fallback: gold columns plus Genie instructions | Genie, dashboard |

**How it is built (task 2.2c stage 1):** `src/pipeline/ontology_yaml.py` reads the YAML (path in the pipeline configuration, PyYAML in the pipeline environment) into `ont_metrics`, `ont_rule_references`, `ont_out_of_scope`, `ont_fiscal_calendar_rules` and three `ont_yaml_*` inputs. `src/pipeline/ontology.sql` generates the data entities, aliases and relationships and merges the YAML inputs. Store names repeat in the data (e.g. three "Pantrywise Express Seattle" stores), so such aliases are kept with `is_ambiguous = true`, like the curated ambiguous terms ("sea salt chips" = LM-SN-01 and LM-SN-04); any other alias that points two ways fails the update. `dq_ontology_checks` (O1–O7) checks coverage, unique keys and that rule pointers name a real page.

**Rule values are never stored** in the ontology or gold. The agent reads the pointer, retrieves the value from the document and cites the page ([ADR-0001](adr/0001-cross-source-questions.md)).

**Tests:**
- every SKU, store and distributor in the data has an entity
- no alias maps to two entities
- every rule pointer's document and page exist in `docs_chunks`
- the metric view's net revenue equals `gold_sales_enriched`

### 3.2 Document layer
1. `ai_parse_document(content, map('version', '2.0'))` over `STREAM read_files('/Volumes/ai_workshop/as1063/raw/pdfs', format => 'binaryFile')` → **streaming table** `docs_parsed` (1 row per document: the parser output as VARIANT with elements, types, page ids and HTML tables, plus page, element and character counts; the PDF bytes are not stored). Streaming means each PDF is parsed once: CI's re-upload of unchanged files is ignored by Auto Loader. A PDF whose content changes under the same name needs a full refresh of `docs_parsed`. `dq_docs_checks` (P1–P5) compares with `ont_documents`: all 10 parsed once, page counts equal the PDFs, doc_ids match, and the scanned doc 08 has OCR text.
2. **Chunking (task 2.4)** runs in the serverless job `docs_chunks_job` (`src/docs/build_chunks.py`, logic in `src/docs/chunking.py`), after the pipeline. Page headers, footers and numbers are dropped. Elements are packed in reading order into chunks of at most about 2,400 characters (about 600 tokens) that **never cross a page**. Tables stay whole, as `cell | cell` rows. A page is split only between elements; then the next chunk repeats about 320 characters (about 80 tokens) of the previous text, and every chunk carries its last section heading. Each chunk's text starts with `<title> (<doc_id>), page <n>` for embedding and citation. With this library every page fits in one chunk: 19 chunks, the largest about 1,700 characters. **Tagging:** chunk text is matched on whole words against `ont_synonyms` (metrics and relative time words left out), giving `entity_ids` (`Type:id`), `skus` and `categories` (named, or of a named product). **Why a job, not the pipeline:** the index needs a Delta change data feed, which pipeline materialized views only expose with extra metadata, and tags must follow ontology changes, which a streaming table would not pick up. The job `MERGE`s into the plain Delta table `docs_chunks` (Change Data Feed on), touching only chunks whose text or tags changed, so the index re-embeds only those. It then writes `dq_chunks_checks` (C1–C7) and fails on any failure.
3. **AI Search index (task 2.5)** `ai_workshop.as1063.docs_chunks_index`, a bundle resource on endpoint `vs-as1063`: a Delta Sync index on `docs_chunks.text`, embedded with `databricks-gte-large-en`, **TRIGGERED** (it changes only when CI syncs it, so there is no cost between deploys). It returns `chunk_id`, `doc_id`, `doc_title`, `page`, `section`, `text`, `has_table` and `entity_ids_text`; `doc_id` and `entity_ids_text` can be used as filters, e.g. to limit a search to doc 07. The developer has `SELECT` through bundle `grants`. In CI, after `docs_chunks_job`, `scripts/sync_search_index.py` waits until the index is online, syncs it and waits for the sync, and then `scripts/check_retrieval.py` asks the ground-truth document questions (D1–D4) and fails unless the cited document page is in the top 3. Ambiguous question terms ("peanut butter") are not used for chunk tags (fixed after 2.4).
4. Check: every document has at least 1 chunk, and document 08 produces non-empty text (an OCR sanity test).

### 3.2a Structured Q&A: Genie space (task 2.6)
- **Resource:** bundle `genie_spaces.larkmoor_sales` (`resources/genie.yml`), title "Larkmoor sales (as1063)", on warehouse `7bbe2fca8b4e88bd`; the developer gets CAN_MANAGE. Its definition is the committed file `src/genie/larkmoor.geniespace.json` (serialized_space, format version 2), **generated** by `scripts/build_genie_space.py`, so nothing is configured by hand in the UI.
- **Sources:** the five gold tables and the metric view `mv_sales_metrics`. Table and column descriptions come from the UC comments written in the pipeline SQL; they are not repeated in the space.
- **Ontology in the space** (from `ontology/larkmoor.yaml`): metric synonyms on the measure columns ("revenue", "sales", "turnover" on `net_revenue_usd`; "rebate volume" on `qualifying_net_revenue_usd`), dimension synonyms from the metric view section, entity matching on the name columns people type (product, brand, region, distributor, retailer, mechanic). The one text instruction holds the fiscal rule, the default meaning of revenue and volume, every curated alias resolved to its filter ("Northline" → `distributor_id = 'D01'`, "sea salt chips 150g" → `sku = 'LM-SN-01'`), the ambiguous terms, and the out-of-scope topics.
- **Curated part** (`src/genie/genie_space.yaml`): 9 example SQL queries (quarter totals, region ranking, product in a region and month, top products, distributor qualifying volume, promotions checked against thresholds **given in the question**, revenue for a SKU list, price checks, a metric-view ratio), joins to `gold_products`, sample questions, and benchmarks. Examples deliberately avoid the graded T1–T4 questions.
- **No policy values** (ADR-0001): limits, ceilings and rebate tiers are not in the space; the instruction says to use only numbers given in the question. A test checks that example SQL uses no number its question does not state.
- **Check in CI:** after deploy, `scripts/check_genie.py` asks T1–T4 as written and in alias phrasings ("our sales", "the western region", "sea salt chips 150g", "Northline's rebate volume") through the Genie conversation API, as the deploy service principal, and fails unless each result shows the 2.0 expected values (within a cent). The same questions are stored as space benchmarks with reference SQL.
- **Dependency:** the deploy service principal needs the "Databricks SQL access" entitlement and CAN USE on the warehouse to create and query the space (granted by an admin on 2026-12-10). The space runs on the Serverless Starter Warehouse `7bbe2fca8b4e88bd`; Genie cannot use serverless jobs compute.
- **Deployed:** space `01f1f258300f154086788c91a56e5fe9`; CI run 47862168997 matched all 9 questions as the service principal.

### 3.3 Chatbot agent (`chat-<id>`)
- **Tools**
  - `search_documents(query)`: returns the top-k chunks with title and page.
  - `ask_genie(question)`: returns Genie's answer, its SQL and the table names used.
- **System prompt contract**
  1. Classify the question: documents, tables, or both.
  2. For "both" questions, first retrieve the rule or threshold from the documents, then ask Genie a question with the thresholds written in explicitly ("promotions starting in Q2 FY2026 where category = Snacks and discount_pct > 25 …").
  3. Cite every fact with `[Doc title, p. N]` or `[table: gold_…]`.
  4. If neither tool returns relevant evidence, say "I don't have that information". Never answer from general knowledge.
  5. Use the compact ontology in the prompt (built from the YAML at deploy time) to resolve names to IDs, pick the right metric and fiscal period, find the governing document through `ont_rule_references`, and decline anything on the out-of-scope list. **Still exactly 2 tools.**
- **Serving**: MLflow agent server → `POST /responses` plus the template's chat UI. MLflow tracing is on.
- **Built (task 2.8):**
  - **Code:** `src/chat_app/`, from the Databricks `agent-openai-agents-sdk` template (OpenAI Agents SDK on `AsyncDatabricksOpenAI`, MLflow `AgentServer`, chat UI cloned at start-up). `agent_server/agent.py` is rewritten: two async `function_tool`s that call `agent_server/tools.py`, which wraps a vendored copy of `larkmoor_tools` (refreshed by `scripts/vendor_tools.py`; a test fails if it differs from `src/larkmoor_tools`). Up to 10 model turns per question.
  - **Model:** `databricks-claude-sonnet-5-5`, taken from the app's `llm-endpoint` resource.
  - **Prompt:** `agent_server/system_prompt.md`, generated by `scripts/build_prompt.py` (about 3,200 tokens). It holds the rules above plus the fiscal rule, the metrics, the names people use, the ambiguous names, the document library, the rule map and the out-of-scope list. It contains no policy values (a test checks).
  - **Identity:** the app's own service principal. The app's resources grant CAN QUERY on the Claude endpoint, CAN RUN on the Genie space, CAN USE on the warehouse, SELECT on the index and CAN EDIT on the trace experiment `chat-as1063-traces`. The schema grant gives it SELECT on the gold tables, which Genie queries as the app. The same principal is listed in the Genie, index and experiment permissions, so later deploys keep its access.
  - **Check:** CI runs `bundle run chat_app`, then `scripts/check_chat.py` asks the 12 example questions and X1 through `/responses`. Each answer must contain the expected facts (numbers within a cent), cite the expected document, and decline X1.
  - **Local result (2026-12-10, my login):** 13/13. Document questions took 3–5 s, table questions 17–26 s (Genie dominates; T2–T4 are just over the 20 s target), "both" questions 27–33 s (within 45 s). Every "both" question searched the documents first, then asked Genie with the limits written in.

### 3.4 MCP server (`mcp-<id>`)
- `search_documents(query, k=5)`: AI Search, same index as the chatbot
- `query_sales(question)`: Genie conversation API
- Optional `run_sql(sql)`: read-only, limited to `gold_*`, with a row cap (not built; left for later)
- **Built (task 2.9):**
  - **Code:** `src/mcp_app/`, from the Databricks `mcp-server-hello-world` template (FastMCP on FastAPI, streamable HTTP at `/mcp`, stateless, the template's security headers and Origin check). `server/tools.py` replaces the example tools with `search_documents(query, k=5, doc_id=None)` and `query_sales(question, conversation_id=None)`. Both return the 2.7 package's `to_dict()`: passages with a `citation`, or Genie's answer with its SQL, tables, rows (first 50) and a `conversation_id` for follow-ups. Errors come back as `ok: false` and `error`. The docstrings tell the client when to use each tool.
  - **Identity:** the app's own service principal, with the chatbot's data access except the Claude endpoint, since the MCP server calls no LLM. The app's resources grant CAN RUN on the Genie space, CAN USE on the warehouse and SELECT on the index. The schema grant gives it SELECT on the gold tables. The principal is also listed in the Genie and index permissions so redeploys keep it.
  - **Callers:** sign in with workspace OAuth, like any Databricks App (CAN USE on the app). Claude Code connects through the repository's `.mcp.json` (server `larkmoor-sales`, URL of `mcp-as1063`). The bearer token is read from the environment variable `DATABRICKS_MCP_TOKEN`, filled from `databricks auth token -p larkmoor`, and is never in Git. `scripts/claude_mcp.sh` gets the token, checks the server and starts Claude Code; the guide is `docs/claude-code-mcp.md`. This replaces the Databricks managed MCP servers, which are not enabled in the workspace (plan note N3).
  - **Check:** CI runs `bundle run mcp_app`, then `scripts/check_mcp.py` speaks MCP over HTTP without a client library. It initializes, checks that exactly the two tools are listed, and calls each once: D1 must return a DOC-02 passage containing 25%, and T1 must run SQL on a gold table returning 11,562,551.25.
  - **Local result (2026-12-10, my login):** both tools listed; D1 in 4.5 s (DOC-02 p. 2 first), T1 in 19.2 s (Genie). A request with the deployed app's Host header is accepted, and a browser request from a foreign Origin gets 403.

The chatbot and MCP server share one `larkmoor_tools` Python package, so the tool logic is written and tested once.

### 3.4a Shared tools package `larkmoor_tools` (task 2.7)
- **Where:** `src/larkmoor_tools/` (`pyproject.toml`, builds as the wheel `larkmoor_tools-0.1.0`; depends only on `databricks-sdk`).
- **`search_documents(query, k=5, doc_id=None)`** → `SearchResult` with `Chunk`s (`chunk_id`, `doc_id`, `doc_title`, `page`, `section`, `text`, `score`, and `citation` = `Doc title (DOC-xx), p. N`). **Hybrid search** (vector + keyword) by default, `ANN` as an option: on D1–D4 both put the cited page in the top 3 at the same ranks; hybrid nearly ties D2 (0.992 vs 0.992) and should help exact codes such as SKUs.
- **`ask_genie(question, conversation_id=None)`** → `GenieAnswer` with `status`, Genie's `text`, the `sql` it ran, `columns`, `rows` (capped at 50, with `row_count` and `truncated`), `tables` read from the SQL, and the conversation and message ids, so a follow-up continues the same conversation. Errors, timeouts and answers without a query come back as a status and an `error`, never as an exception, so the agent can report them.
- **Transport:** every call goes through one `do(method, path, body, query)` interface. In production it is the Databricks SDK API client with default authentication (the app's service principal in an app, the deploy service principal in CI, the `larkmoor` profile locally), wrapped with retries on rate limits. Tests pass a fake, so the unit tests need no network and no SDK.
- **Configuration:** `LarkmoorTools.from_env()` reads `LARKMOOR_INDEX`, `LARKMOOR_GENIE_SPACE_ID` and optionally `LARKMOOR_SEARCH_QUERY_TYPE`, set by the bundle on each app. No ids are in the package code (a test checks).
- **Used by CI:** `scripts/check_retrieval.py` and `scripts/check_genie.py` call the package, so every deploy exercises it as the service principal.
- **How the apps get it (decided in 2.8):** an app only receives its own folder, so each app carries a committed copy of the package (`src/chat_app/larkmoor_tools`, `src/mcp_app/larkmoor_tools`), refreshed by `scripts/vendor_tools.py`. Tests fail if a copy differs from `src/larkmoor_tools`, so the code is still written once. (The earlier plan was to ship a wheel; a copy needs no build step and works the same locally and deployed.)

### 3.5 Dashboard
Pages:
1. Net revenue: a quarterly trend, a region × category matrix and KPI tiles.
2. Promotions: number of promotions, promotional discount spend, and promo share of revenue by category.

Filters: region, category, quarter.

- **Built (task 3.4, not yet deployed):**
  - **Code:** `scripts/build_dashboard.py` generates `src/dashboard/larkmoor_sales.lvdash.json`, in the format of a dashboard exported from the UI (two Databricks reference exports were used for the widget specs). The dashboard is written as code like the Genie space, so it is reviewed in PRs. Edit the generator, not the dashboard in the UI.
  - **Datasets:** `gold_revenue_by_period` and `gold_promotions_enriched`. Tables are named without catalog or schema; the bundle sets `dataset_catalog` and `dataset_schema`.
  - **Page 1, Net revenue:** tiles for net revenue, units and promo share of net revenue; net revenue by quarter, stacked by category; net revenue by region and category.
  - **Page 2, Promotions:** tiles for the number of promotions, discount spend and average discount; promo share of net revenue by category; promotions by start quarter and mechanic; the promotion list (discount %, days, overlap, units, discount and net revenue). Policy limits are not on the dashboard (ADR-0001); the text points to doc 02 and the chatbot.
  - **Filters (global, all pages):** region, category and quarter, applied to both datasets. For promotions, the quarter is the start quarter (doc 02 §4).
  - **Deploy:** `resources/dashboard.yml` deploys and publishes it on the SQL warehouse. Viewers use their own access (`embed_credentials: false`); reviewer access is task 3.5. After the deploy, `scripts/check_dashboard.py` confirms it is published and that each dataset's totals (net revenue, units, discounts, promo net revenue, 134 promotions) equal the CSV totals to the cent.

## 4. Repository layout (planned)

```
participant-pack/                 # GitHub repo (ADR-0003)
├── data/                         # source CSVs + PDFs, uploaded by CI (ADR-0002)
├── .github/workflows/ci.yml
└── larkmoor-lab/                 # bundle root
├── databricks.yml                # bundle, 1 target
├── resources/                    # pipeline, jobs, search index, genie space, apps, dashboard
├── ontology/larkmoor.yaml       # ADR-0004 single source of vocabulary
├── src/
│   ├── pipeline/                 # Lakeflow SQL (bronze, gold, ontology tables)
│   ├── semantic/                 # metric view DDL, run by a bundle job
│   ├── docs_ingest/              # parse + chunk + index job
│   ├── larkmoor_tools/           # shared retrieval + Genie clients
│   ├── chat_app/                 # agent template app
│   └── mcp_app/                  # MCP server app
├── src/dashboard/larkmoor_sales.lvdash.json  # generated by scripts/build_dashboard.py
├── tests/                        # unit + smoke + eval set
├── docs/                         # PRD, SAD, plan, ADRs, deck
└── pyproject.toml
```

## 5. Security
- **Identity**: each app runs as its own service principal, with SELECT on my schema, CAN QUERY on the vector index and the serving endpoints, and CAN RUN on the Genie space. This is the app's own authorization, as the brief requires.
- **CI**: an OAuth M2M service principal from CloudOps. `DATABRICKS_HOST`, `DATABRICKS_CLIENT_ID` and `DATABRICKS_CLIENT_SECRET` are GitHub Actions repository secrets. Runtime secrets live in a Databricks secret scope. No tokens in Git, enforced by a `gitleaks` CI job.
- **Data access**: the MCP `run_sql` tool is read-only and limited to an allow-list of tables. The source volume is read-only.
- **Access grants**: `ai-native-reviewers` gets CAN USE on both apps and access to Genie and the dashboard, declared in the bundle so the grants are reproducible.

## 6. Cost (workshop scale)
Everything is serverless and scales to zero, except the apps and the vector search endpoint.

| Item | Driver | Estimate |
|---|---|---|
| Lakeflow pipeline | A few minutes per run, about 166k rows | Negligible |
| `ai_parse_document` | 10 PDFs, about 20–30 pages, one run | Negligible |
| AI Search endpoint | 1 standard endpoint, small index | Largest fixed cost. Share or delete it after results are announced. |
| Apps (×2) | Small instances, always on until results | Moderate |
| Claude via Foundation Model API | Pay per token. About 5–10k tokens per multi-tool question | Low at review volume |

## 7. Production scale on the 3 major clouds
The design maps 1:1 onto Databricks on AWS, Azure or GCP. Only the edges change:

| Concern | AWS | Azure | GCP |
|---|---|---|---|
| Raw landing | S3 + UC external location | ADLS Gen2 | GCS |
| Identity / SSO | IAM Identity Center → SCIM | Entra ID | Cloud Identity |
| Secrets | Secrets Manager-backed scope | Key Vault-backed scope | Secret Manager |
| Networking | PrivateLink | Private Link / VNet injection | Private Service Connect |
| CI runners | GitHub Actions self-hosted runners on EKS (or GitHub-hosted) | AKS | GKE |

At production scale I would also add:
- Dev, test and prod bundle targets
- Incremental (streaming) ingestion
- Per-user on-behalf-of auth so answers respect row-level security
- AI Gateway rate limits and guardrails
- An eval gate in CI
- Inference tables for monitoring
