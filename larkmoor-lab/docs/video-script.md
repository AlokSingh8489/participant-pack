# Demo video script (task 4.11)

Target length 8–12 minutes. Covers what the plan asks for: architecture; a live question and answer, including one
that needs documents and tables; the dashboard; an MCP tool called from Claude Code; the CI pipeline deploying; one
moment where I corrected or overrode the AI; and what I would build next.

## 1. Intro (0:00–0:45)
- I'm Alok, ID as1063.
- This is the Larkmoor Foods sales assistant, built on Databricks.
- One question can need the policy documents, the sales data, or both.
- Today people read the PDFs and query the tables separately.
- The assistant answers either kind in one place, with sources.

## 2. Architecture (0:45–2:30) — show the SAD diagram or kickoff deck slide 5
- The source data is 5 CSV tables and 12 policy PDFs, all in Git.
- CI uploads them to a Unity Catalog volume.
- A Lakeflow pipeline builds bronze, then gold tables, with quality checks.
- A metric view defines revenue, units and discounts once.
- The PDFs are parsed into page-aware chunks, indexed in AI Search.
- The ontology layer sits in the middle: entities, synonyms, and pointers to the rules.
- It stores *where* a rule lives, never a copy of its value.
- A Genie space answers table questions over the gold tables.
- The chat app routes each question to documents, tables or both.
- The same tools are exposed through my own MCP server.
- Everything is defined as code in one Databricks bundle.

## 3. Live chat demo (2:30–5:00) — chat-as1063
- **Documents question:** "How long can a trade promotion run?"
  - The answer is 4 weeks, citing the policy doc section and page.
- **Tables question:** "What was total net revenue in Q2 FY2026?"
  - The answer is $11,562,551.25, and I'll show the SQL Genie ran.
- **Both:** the Northline rebate question.
  - The rebate tier comes from the distributor agreement.
  - The volume comes from the sales tables.
  - The answer is $47,872.99, with both sources shown.
- **Out of scope:** a question it should decline.
  - It declines and says why.
- Every answer is traced in MLflow. I'll show one trace briefly.

## 4. Dashboard (5:00–6:00)
- An AI/BI dashboard over the same gold tables.
- It shows revenue by period, region, channel and top products.
- It uses the same numbers as Genie, because both read the same metric definitions.
- CI checks that its queries match the CSVs.

## 5. MCP from Claude Code (6:00–7:00)
- My MCP server runs as a Databricks app.
- It has two tools, `search_documents` and `query_sales`.
- In Claude Code I ask a sales question, and it calls `query_sales`.
- Developers get the same answers inside their own tools.

## 6. CI/CD (7:00–8:15) — GitHub Actions
- Every PR runs ruff, pytest and bundle validate.
- A merge to main deploys with a service principal, never my own login.
- The deploy also refreshes the data and rebuilds the index.
- It then runs graded checks: retrieval, Genie, chat and MCP.
- I'll show one green run, about 17 minutes end to end.
- A real moment from this week: the CI principal was replaced.
  - The pipeline adopted the existing resources instead of duplicating them.

## 7. Quality and evaluation (8:15–9:00)
- I have 13 graded questions, and all 13 pass.
- An extended eval set has 39 questions, each with an independently computed answer.
- Answers are checked twice: once in Python, once in SQL.
- They're also checked against the live gold tables.

## 8. Where I overrode the AI (9:00–10:00)
- The AI suggested storing rule values in the ontology, with a CI check.
- I chose pointers only: document, section and page.
- That way a rule value can never go stale in two places.
- That's now ADR-0001.
- Another example: the AI planned build and setup together in week 1.
- I made setup a phase of its own first.
- Every such decision is in my methodology workbook.

## 9. What I'd build next (10:00–11:00)
- MLflow scoring with and without the ontology, to measure its gain.
- Scheduled refreshes instead of deploy-time refreshes.
- Incremental document updates as policies change.
- Access per role, for example sales reps versus finance.
- Feedback buttons in the chat, feeding the eval set.

## 10. Close (11:00–11:30)
- To recap: one assistant over documents and data, governed and tested.
- It's deployed only through CI and fully reproducible from Git.
- Thank you.

## Before recording
- Ask the chatbot the Northline question once, and use the figure it gives. $47,872.99 comes from the kickoff deck.
- The documents example is eval question ED1.
- Open the Genie space from the Databricks UI. It was recreated on 2026-12-15 with a new ID.
- The second override example (setup before build) is in the Decision Log, marked "No".
