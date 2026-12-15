# Larkmoor Foods sales assistant

An assistant for Larkmoor Foods' sales and commercial teams, built on Databricks for the AI Native Workshop. It
answers questions from **10 business documents** (policies, agreements, procedures, research) and **21 months of
weekly sales data** (January 2025 to September 2026), and it can combine both in one answer. For example: "Which Q2 FY2026 promotions broke the
trade promotion policy?" needs the limits from the policy document and the promotions from the sales tables.

| Surface | What it is | Name |
|---|---|---|
| **Chatbot** | A Databricks App with a chat UI and a `/responses` API. Claude with two tools: document search and Genie. Every fact is cited; out-of-scope questions are declined. | `chat-as1063` |
| **MCP server** | The same two tools for Claude Code and other MCP clients. | `mcp-as1063` |
| **Genie space** | Plain-English questions over the sales tables. | Larkmoor sales (as1063) |
| **Dashboard** | AI/BI dashboard: net revenue and promotions, with region, category and quarter filters. | Larkmoor sales (as1063) |

Everything is declared in one Databricks bundle and deployed by GitHub Actions on every merge to `main`. Each
deploy ends with checks that ask the deployed Genie space, chatbot and MCP server known questions and compare the
answers with independently computed ones.

> **Status (2026-12-14).** Phases 1 and 2 are deployed and checked: data pipeline, document search, Genie,
> chatbot (12/12 example questions and the decline case) and MCP server. Phase 3 is in progress: the 39-question
> evaluation set and the dashboard are built but not yet merged or deployed; scoring, tuning and reviewer access
> follow. See [the project plan](larkmoor-lab/docs/project-plan.md).

## Contents

- [How it works](#how-it-works)
- [Repository layout](#repository-layout)
- [Set up](#set-up)
- [Deploy](#deploy)
- [Use it](#use-it)
- [Develop](#develop)
- [Troubleshooting](#troubleshooting)
- [Documents](#documents)

## How it works

```
data/tables/*.csv ──► bronze ──► gold tables ──► metric view ──┬──► Genie space ──┐
data/pdfs/*.pdf ───► parsed pages ──► chunks ──► AI Search index ─┐                 │
                                                                  ├── larkmoor_tools ┼──► chatbot (Claude) ──► users
ontology/larkmoor.yaml ──► names, aliases, rules, out of scope ───┘   (2 tools)      └──► MCP server ──► Claude Code
gold tables ──► AI/BI dashboard
```

1. **Data** (`src/pipeline/`): a Lakeflow pipeline loads the CSVs into bronze tables and builds five gold tables
   (sales by store, product and week; revenue by quarter; products; promotions; distributor volumes). A Unity
   Catalog metric view defines the measures once (net revenue, units, promo share).
2. **Documents** (`src/docs/`, `src/pipeline/docs.sql`): `ai_parse_document` reads the PDFs, including one scanned
   page. A job splits them into page-based chunks with their document, page and section, and an AI Search index
   (hybrid: vector and keyword) serves them.
3. **Ontology** (`ontology/larkmoor.yaml`): the single source of vocabulary. Product and distributor aliases,
   ambiguous names, metric definitions, the fiscal calendar, which document governs which rule, and what is out of
   scope. The Genie instructions, the chatbot's system prompt and the metric view are generated from it.
4. **Tools** (`src/larkmoor_tools/`): one small package with `search_documents` and `ask_genie`. The chatbot and
   the MCP server each carry a copy of it.
5. **Policy values stay in the documents.** Discount limits, price ceilings and rebate tiers are never stored in
   tables or prompts. For a question that needs both sources, the agent reads the rule from the document first,
   then asks Genie with the limit written into the question ([ADR-0001](larkmoor-lab/docs/adr/0001-cross-source-questions.md)).

The full design, security, cost and production notes are in the [SAD](larkmoor-lab/docs/SAD.md).

## Repository layout

```
participant-pack/                     # this repository
├── README.md
├── .github/workflows/ci.yml          # test → validate → deploy (main only) → post-deploy checks
├── .mcp.json                         # Claude Code connection to the MCP server (token from an env variable)
├── data/                             # source data: tables/*.csv and pdfs/*.pdf, uploaded by CI
├── AI-Native-Workshop-Problem-Statement.pdf, Methodology-Template.xlsx   # the brief and the blank template
└── larkmoor-lab/                     # the Databricks bundle
    ├── databricks.yml                # bundle, variables, target "workshop"
    ├── resources/                    # what gets deployed: schema and volume, pipeline, jobs, AI Search,
    │                                 #   Genie space, metric view job, chatbot and MCP apps, dashboard
    ├── ontology/larkmoor.yaml        # vocabulary, rules, out of scope (generates prompt, Genie, metric view)
    ├── src/
    │   ├── pipeline/                 # Lakeflow SQL: bronze, gold, documents, ontology tables
    │   ├── docs/                     # chunking job
    │   ├── metric_view/              # generated metric view DDL and the job that creates it
    │   ├── genie/                    # Genie space definition (YAML) and its generated JSON
    │   ├── dashboard/                # generated dashboard (.lvdash.json)
    │   ├── larkmoor_tools/           # shared tools package
    │   ├── chat_app/                 # chatbot (Databricks agent template)
    │   └── mcp_app/                  # MCP server (Databricks MCP template)
    ├── scripts/                      # generators, post-deploy checks, helpers (see "Develop")
    ├── tests/                        # unit tests; tests/eval/ holds the expected answers and eval set
    └── docs/                         # PRD, SAD, plan, ADRs, gold tables, Claude Code guide, workbook
```

## Set up

These steps are needed once, to deploy the project into a workspace. Using the deployed apps needs none of them:
see [Use it](#use-it).

### 1. Databricks workspace

The bundle's target `workshop` (`larkmoor-lab/databricks.yml`) points at one workspace and needs:

| Need | Used for | In this project |
|---|---|---|
| Unity Catalog catalog | All tables, the volume, the index and the metric view live in one schema | `ai_workshop`; the bundle creates schema `as1063` |
| Serverless SQL warehouse | Genie and the dashboard | `7bbe2fca8b4e88bd` (variable `warehouse_id`) |
| Serverless jobs and Lakeflow pipelines | Pipeline, chunking job, metric view job | serverless |
| AI Search (vector search) endpoint | The document index | `vs-as1063`, `databricks-gte-large-en` embeddings |
| Databricks Apps | Chatbot and MCP server | |
| Foundation Model API | Claude for the chatbot | `databricks-claude-sonnet-5-5` |
| Genie, AI/BI dashboards | | |

**A deploy service principal** with OAuth M2M credentials. It owns everything it deploys. It needs:
- the right to create a schema in the catalog;
- the **Databricks SQL access** entitlement and **CAN USE** on the warehouse (Genie and the dashboard run SQL);
- permission to create apps, jobs, pipelines and AI Search indexes.

Each app runs as its own service principal, created by Databricks. The bundle grants it exactly what it needs:
the index, the Genie space, the warehouse, SELECT on the schema, and the Claude endpoint for the chatbot.

### 2. GitHub repository secrets

In **Settings → Secrets and variables → Actions**:

| Secret | Value |
|---|---|
| `DATABRICKS_HOST` | Workspace URL, e.g. `https://adb-7405606500222207.7.azuredatabricks.net` |
| `DATABRICKS_CLIENT_ID` | The deploy service principal's application ID |
| `DATABRICKS_CLIENT_SECRET` | Its OAuth secret |
| `DATABRICKS_DEVELOPER_USER` | Your workspace login. It gets CAN MANAGE on the apps, Genie space and dashboard, and is kept out of the repository. |

No token or secret is ever committed. The deploy uses only these secrets.

### 3. Deploying under another ID or workspace

The project is named after the Sigmoid ID `as1063`. To deploy a second copy, change:

- `larkmoor-lab/databricks.yml`: the variables `schema`, `source_volume_path` and `warehouse_id`, and the target's
  `host`;
- `.github/workflows/ci.yml`: the 7 deploy steps that name `as1063` (volume path, index, Genie title, app names,
  dashboard title);
- `.mcp.json`: the MCP server's URL;
- then regenerate the metric view: `python3 scripts/build_metric_view.py`. Its DDL names the catalog and schema.

Everything else takes the schema from the bundle variables.

### 4. Your local tools

| Tool | Why | Check |
|---|---|---|
| Python 3.11 | Tests, generators, checks | `python3 --version` |
| Databricks CLI ≥ 0.250 | Read-only checks, local runs, `bundle validate` | `databricks --version` |
| `uv` | Running an app locally | `uv --version` |
| `pdftotext` (poppler), optional | One test reads the PDFs; it is skipped without it | `pdftotext -v` |
| Claude Code, optional | Using the MCP server | `claude --version` |

Sign in to the workspace with your own account (browser sign-in, U2M OAuth) under the profile `larkmoor`:

```bash
databricks auth login --host https://adb-7405606500222207.7.azuredatabricks.net -p larkmoor
databricks current-user me -p larkmoor
```

## Deploy

**Deploys happen only in GitHub Actions**, from `main`. Do not run `databricks bundle deploy` from a laptop: the
deployed objects belong to the deploy service principal, and a local deploy would create a second copy owned by
you.

1. Work on a branch and open a pull request. CI runs `test` (ruff and pytest) and `validate` (`bundle validate`).
2. Merge to `main`. The `deploy` job runs these steps in order, and any failure turns the run red:

| Step | What it does |
|---|---|
| `bundle deploy -t workshop` | Creates or updates everything in `resources/` |
| `upload_source_data.py` | Uploads `data/` to the volume `/Volumes/ai_workshop/as1063/raw` (overwrites, then checks every file's size) |
| `bundle run larkmoor_pipeline` | Rebuilds bronze and gold, the ontology tables and the parsed documents |
| `bundle run metric_view_job` | Creates the metric view and checks it against gold |
| `bundle run docs_chunks_job` | Rebuilds the document chunks |
| `sync_search_index.py` | Syncs the AI Search index and waits until it is ready |
| `check_retrieval.py` | D1–D4: the cited page must be in the top 3 search results |
| `check_genie.py` | Asks Genie T1–T4 (also with aliases) and B4's volume; compares with `tests/eval/expected_answers.json` |
| `bundle run chat_app` | Deploys the chatbot's code and starts it |
| `check_chat.py` | Asks the chatbot the 12 example questions and the decline case through `/responses` |
| `bundle run mcp_app` | Deploys and starts the MCP server |
| `check_mcp.py` | Lists the MCP tools and calls each once |
| `check_dashboard.py` | Checks the dashboard is published and its totals match the CSVs |

A full deploy takes about 15–20 minutes (recent runs: 16–17), mostly the pipeline, the index sync and the apps
starting.
`workflow_dispatch` (Actions → ci → Run workflow) runs only `test` and `validate`; to redeploy, merge to `main`.

## Use it

### Chatbot

Open `chat-as1063` from **Compute → Apps** in the workspace, and sign in with your workspace account (you need CAN
USE on the app). Try:

- *What is the maximum discount the trade promotion policy allows on a Snacks promotion?* (documents)
- *What was Larkmoor's total net revenue in Q2 FY2026?* (tables)
- *What volume rebate does Northline Distribution earn for Q2 FY2026?* (both: tiers from the agreement, volume
  from the tables)
- *Which competitor sells the most kettle chips in the West region?* (declined: no competitor data)

Answers cite their sources as `[Trade promotion policy (DOC-02), p. 2]` or `[table: gold_revenue_by_period]`.
Document questions take about 5 s, table questions about 20 s, combined questions about 30 s.

The same agent answers on the API, which is what CI uses:

```bash
python3 larkmoor-lab/scripts/check_chat.py --app chat-as1063 --only T1 --show
```

### MCP server (Claude Code)

```bash
larkmoor-lab/scripts/claude_mcp.sh      # fresh token, connection check, then starts Claude Code
```

Approve the server `larkmoor-sales`, then ask, e.g. "Use query_sales: what was total net revenue in Q2 FY2026?".
The full guide is [docs/claude-code-mcp.md](larkmoor-lab/docs/claude-code-mcp.md).

### Genie space and dashboard

Both are named **Larkmoor sales (as1063)**: the Genie space under **Genie**, the dashboard under **Dashboards**.
Genie answers plain-English questions about the sales tables and shows its SQL. It does not know the policy
limits, which live in the documents: give the limit in the question, or ask the chatbot.

## Develop

### First time

```bash
git clone <this repository> && cd participant-pack/larkmoor-lab
python3 -m venv .venv && . .venv/bin/activate
pip install ruff pytest pyyaml==6.0.2 databricks-sdk==0.102.0
ruff check . && pytest -q
```

`pytest -q` runs offline in a few seconds: SQL and config tests, generated files up to date, the tools with a
fake transport, the expected answers recomputed from the CSVs, and the evaluation set recomputed in SQLite. One
live test needs `LARKMOOR_LIVE=1` and a signed-in profile.

### Generated files: edit the source, run the generator

These files are committed and **generated**. Edit the source, regenerate, and commit both. A test fails if a
generated file is out of date, and `--check` tells you without writing.

| Source | Generator | Output |
|---|---|---|
| `ontology/larkmoor.yaml` | `scripts/build_prompt.py` | the chatbot's `src/chat_app/agent_server/system_prompt.md` |
| `ontology/larkmoor.yaml`, `src/genie/genie_space.yaml` | `scripts/build_genie_space.py` | `src/genie/larkmoor.geniespace.json` |
| `ontology/larkmoor.yaml` | `scripts/build_metric_view.py` | `src/metric_view/mv_sales_metrics.sql` |
| `scripts/build_dashboard.py` (the dashboard is defined in it) | the same script | `src/dashboard/larkmoor_sales.lvdash.json` |
| `src/larkmoor_tools/larkmoor_tools/` | `scripts/vendor_tools.py` | the copies in `src/chat_app/` and `src/mcp_app/` |
| `data/tables/*.csv` (and document facts in the script) | `tests/eval/compute_ground_truth.py` | `tests/eval/expected_answers.json` (the 12 examples + X1) |
| the same | `tests/eval/compute_eval_set.py` | `tests/eval/eval_set.json` (39 more questions) |

```bash
for g in build_prompt build_genie_space build_metric_view build_dashboard vendor_tools; do
  python3 scripts/$g.py --check || echo "regenerate: python3 scripts/$g.py"
done
```

Do not edit the Genie space or the dashboard in the UI: the next deploy would overwrite or reject the change.

### Running the apps locally

Each app runs locally against the real index and Genie space with your own login. See
[src/chat_app/README.md](larkmoor-lab/src/chat_app/README.md) and
[src/mcp_app/README.md](larkmoor-lab/src/mcp_app/README.md). Point the checks at a local server with `--url`:

```bash
python3 scripts/check_chat.py --url http://localhost:8000 --only D1,T1,X1 --show
python3 scripts/check_mcp.py --url http://localhost:8001
```

### Methodology workbook

`docs/Methodology-Workbook.xlsx` is the workshop's time and decision log. It is append-only: add rows with the
script, never by hand, and close the file in Excel first.

```bash
python3 scripts/methodology_log.py time 2026-12-14 "Coding: ..." "Claude Code" "what was generated" "what I changed" --hours 1
python3 scripts/methodology_log.py decision "..." "(a) ... (b) ..." "why" "(a)" "Yes"
```

### Ways of working

- One task per branch and pull request. Merge only when the `test` and `validate` jobs pass.
- After each merge, check the deploy run. The post-deploy checks are the acceptance tests.
- Add files to commits by explicit path (the repository root holds a local credentials file that must never be
  committed), and never commit tokens.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Deploy fails with "deployment requires destructive actions" | A resource change would recreate something, e.g. the AI Search index | Find which field forces a recreate (`bundle deploy` prints it). For the index, `columns_to_sync` must stay out of `resources/search.yml` |
| Deploy fails with a "dashboard has been modified remotely" style error | Someone edited the dashboard in the UI | Copy the change into `scripts/build_dashboard.py`, regenerate, and merge |
| `check_genie.py` or `check_chat.py` fails on table questions with a permission error | The service principal lacks Databricks SQL access or CAN USE on the warehouse | Ask a workspace admin to grant them |
| Local commands fail with "Unauthorized access to Org" | Your workspace access is off or your sign-in is stale | `databricks auth login -p larkmoor`; if that does not help, ask the workspace admin |
| Claude Code shows `larkmoor-sales` failed | The MCP token expired (about an hour) | Run `scripts/claude_mcp.sh` again |
| A test says a generated file is out of date | A source changed without regenerating | Run the generator the test names |

## Documents

| Document | What it is |
|---|---|
| [PRD](larkmoor-lab/docs/PRD.md) | Users, questions, scope and success measures |
| [SAD](larkmoor-lab/docs/SAD.md) | Architecture, data flow, security, cost, production on AWS, Azure or GCP |
| [Project plan](larkmoor-lab/docs/project-plan.md) | Tasks, status, milestones, risks, changes |
| [ADRs](larkmoor-lab/docs/adr/) | 0001 cross-source questions, 0002 source data delivery, 0003 GitHub instead of GitLab, 0004 ontology layer, 0005 our own MCP server, 0006 configuration generated as code |
| [Kickoff deck](larkmoor-lab/docs/kickoff-deck/kickoff-deck.pptx) | 8 slides for Larkmoor leadership; built from `build.py` beside it with the deck skill, never edited by hand |
| [Gold tables](larkmoor-lab/docs/gold-tables.md) | Every gold table: grain, columns, logic, checks |
| [Claude Code and MCP](larkmoor-lab/docs/claude-code-mcp.md) | Calling the tools from Claude Code |
| [Methodology workbook](larkmoor-lab/docs/Methodology-Workbook.xlsx) | Time log, tool usage, decision log |

The chatbot and MCP server start from Databricks app templates
([databricks/app-templates](https://github.com/databricks/app-templates)), under the Databricks License; their
READMEs say which files were changed.
