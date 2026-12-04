# Solution architecture document: Larkmoor sales assistant

| | |
|---|---|
| Status | Draft v0.1 |
| Related | [PRD](PRD.md), [Project plan](project-plan.md), [ADR-0001](adr/0001-cross-source-questions.md), [ADR-0002](adr/0002-source-data-delivery.md) |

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

**Bronze** (`bronze_sales`, `bronze_products`, `bronze_stores`, `bronze_promotions`, `bronze_distributors`): a 1:1 load of the CSVs from `/Volumes/ai_workshop/as1063/raw/tables/` (bundle variable `source_volume_path`) with explicit types.

**Gold** (designed for Genie questions and the dashboard):

| Table | Grain | Key derived columns |
|---|---|---|
| `gold_sales_enriched` | store × sku × week | `year`, `quarter` (`'Q2 FY2026'`), `month`, `region`, `channel`, `retailer`, `distributor_id/name`, `category`, `brand`, `product_name`, `pack_size`, `is_promo` |
| `gold_revenue_by_period` | quarter × region × category | net/gross revenue, discount, units (dashboard) |
| `gold_promotions_enriched` | promotion | `category`, `product_name`, `duration_days`, `duration_weeks`, `start_quarter`, `overlaps_other_promo` (same sku and region, overlapping dates), `promo_net_revenue`, `promo_units` |
| `gold_distributor_quarterly_volume` | distributor × quarter | `qualifying_net_revenue` (all stores the distributor supplies, including Online stores mapped to it) |
| `gold_products` | sku | product attributes and `list_price_usd` |

These tables store **facts only**. Policy thresholds (max discount, price ceilings, rebate tiers) are **not** hard-coded into them. They stay in the documents and are applied at question time (see [ADR-0001](adr/0001-cross-source-questions.md)).

### 3.2 Document layer
1. `ai_parse_document(content)` over `read_files('/Volumes/ai_workshop/as1063/raw/pdfs', format => 'binaryFile')` → `docs_parsed` (1 row per document, with elements and page numbers).
2. Explode to page-level text, then split into chunks of about 600 tokens with about 80 tokens of overlap that never cross a page. Tables stay whole where possible. Result: `docs_chunks(chunk_id, doc_id, doc_title, page, text)`. Change Data Feed is turned on.
3. AI Search Delta Sync index on `text`, returning `doc_title` and `page` for citations.
4. Check: every document has at least 1 chunk, and document 08 produces non-empty text (an OCR sanity test).

### 3.3 Chatbot agent (`chat-<id>`)
- **Tools**
  - `search_documents(query)`: returns the top-k chunks with title and page.
  - `ask_genie(question)`: returns Genie's answer, its SQL and the table names used.
- **System prompt contract**
  1. Classify the question: documents, tables, or both.
  2. For "both" questions, first retrieve the rule or threshold from the documents, then ask Genie a question with the thresholds written in explicitly ("promotions starting in Q2 FY2026 where category = Snacks and discount_pct > 25 …").
  3. Cite every fact with `[Doc title, p. N]` or `[table: gold_…]`.
  4. If neither tool returns relevant evidence, say "I don't have that information". Never answer from general knowledge.
- **Serving**: MLflow agent server → `POST /responses` plus the template's chat UI. MLflow tracing is on.

### 3.4 MCP server (`mcp-<id>`)
- `search_documents(query, k=5)`: AI Search, same index as the chatbot
- `query_sales(question)`: Genie conversation API
- Optional `run_sql(sql)`: read-only, limited to `gold_*`, with a row cap

The chatbot and MCP server share one `larkmoor_tools` Python package, so the tool logic is written and tested once.

### 3.5 Dashboard
Pages:
1. Net revenue: a quarterly trend, a region × category matrix and KPI tiles.
2. Promotions: number of promotions, promotional discount spend, and promo share of revenue by category.

Filters: region, category, quarter.

## 4. Repository layout (planned)

```
participant-pack/                 # GitHub repo (ADR-0003)
├── data/                         # source CSVs + PDFs, uploaded by CI (ADR-0002)
├── .github/workflows/ci.yml
└── larkmoor-lab/                 # bundle root
├── databricks.yml                # bundle, 1 target
├── resources/                    # pipeline, jobs, apps, dashboard, genie, permissions
├── src/
│   ├── pipeline/                 # Lakeflow SQL (bronze, gold)
│   ├── docs_ingest/              # parse + chunk + index job
│   ├── larkmoor_tools/           # shared retrieval + Genie clients
│   ├── chat_app/                 # agent template app
│   └── mcp_app/                  # MCP server app
├── dashboards/larkmoor.lvdash.json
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
