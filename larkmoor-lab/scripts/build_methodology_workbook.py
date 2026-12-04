"""Create larkmoor-lab/docs/Methodology-Workbook.xlsx from the workshop template,
filled with the planning work done so far. The template itself is not modified."""
import sys

from openpyxl import load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import PatternFill

src, dst = sys.argv[1], sys.argv[2]
wb = load_workbook(src)
YELLOW = PatternFill("solid", fgColor="FFFF00")

# ---------- Time Log ----------
time_log = [
    ("2026-12-04", "Planning: brief review", "Claude Code",
     "Listed the participant pack; read the problem statement PDF and summarised the 7 build parts, required stack, example questions, engineering rules and deliverables",
     "Nothing changed; used the summary to decide the planning order: requirements, then tech stack, then architecture"),
    ("2026-12-04", "Planning: PRD, SAD, ADR-0001, project plan", "Claude Code",
     "Read policy docs 02, 03, 04 and the CSV headers, then drafted docs/PRD.md, docs/SAD.md (tech stack + architecture), docs/adr/0001-cross-source-questions.md and docs/project-plan.md",
     "Reviewed the drafts; changes followed in the next sessions. ADR-0001 left as Proposed for my review"),
    ("2026-12-04", "Planning: project plan, Phase 1", "Claude Code",
     "Added task 1.1 (connect Claude Code to the Databricks workspace) with CLI login, managed MCP servers and a dev-only/no-local-deploy rule; turned Phase 1 into a task table",
     "The task was my idea: the AI's first plan had no step for connecting Claude Code to Databricks"),
    ("2026-12-04", "Planning: brief check on PDF parsing", "Claude Code",
     "Quoted brief sections 4 and 5: PDFs parsed with ai_parse_document, chunk table in my schema, AI Search index; a separate parsed-docs table is optional",
     "Used the answer to restructure the plan (next entry)"),
    ("2026-12-04", "Planning: project plan, Phases 1-2", "Claude Code",
     "Split Phase 1 into setup and configuration only (connect, confirm resources, CI skeleton, AI Search endpoint) and Phase 2 into tables, documents and agents (tasks 2.1-2.9)",
     "Overrode the AI's week-1 plan, which mixed CI setup with building the pipeline and PDF parsing. I want all configuration done before building"),
    ("2026-12-04", "Planning: project plan, Phase 3", "Claude Code",
     "Explained Phase 3 task by task, then rewrote it as tasks 3.1-3.6 (eval set, MLflow scoring, tuning loop, dashboard, reviewer access, smoke test) with measurable M3 targets",
     "Asked for this because the AI's Phase 3 bullets were too vague to act on"),
    ("2026-12-04", "Planning: project plan, Phase 4", "Claude Code",
     "Traced every Phase 4 task to brief sections 7, 8, 9, 11, 12; found a missing item (GitLab Reporter access for reviewers) and two items placed too late (kickoff deck, methodology workbook); rewrote Phase 4 as deliverables 4.1-4.13",
     "Challenged the AI to show where each task came from in the brief, which exposed the gaps; asked for a simple deliverables list instead of bullets"),
    ("2026-12-05", "Documentation: methodology workbook", "Claude Code",
     "Created this workbook from Methodology-Template.xlsx and filled the Time Log and Decision Log with the planning work so far",
     "Durations left for me to fill in: the AI cannot know how long I spent"),
]
ws = wb["Time Log"]
for i, (date, area, tool, gen, changed) in enumerate(time_log, start=2):
    ws.cell(i, 1, date)
    ws.cell(i, 2).value = None
    ws.cell(i, 2).fill = YELLOW
    ws.cell(i, 2).number_format = "0.0"
    ws.cell(i, 3, area)
    ws.cell(i, 4, tool)
    ws.cell(i, 5, gen)
    ws.cell(i, 6, changed)
ws["B2"].comment = Comment(
    "Yellow cells: enter the hours you actually spent. They feed the Tool Usage Summary.", "Claude Code")
ws["C2"].comment = Comment(
    "Start each area with Planning:, Coding:, Testing: or Documentation: so the Tool Usage Summary percentages count it.",
    "Claude Code")
last = 1 + len(time_log)

# ---------- Tool Usage Summary ----------
ts = wb["Tool Usage Summary"]
rng_h = "'Time Log'!$B$2:$B$200"
rng_a = "'Time Log'!$C$2:$C$200"
ts["B2"] = f"=SUM({rng_h})"
ts["B2"].number_format = "0.0"
for row, prefix in ((3, "Planning"), (4, "Coding"), (5, "Testing"), (6, "Documentation")):
    ts.cell(row, 2, f'=IF($B$2=0,"",SUMIF({rng_a},"{prefix}*",{rng_h})/$B$2)')
    ts.cell(row, 2).number_format = "0%"
ts["B3"].comment = Comment(
    "Percentages sum the Time Log hours whose 'Area worked on' starts with this word. They stay blank until hours are entered.",
    "Claude Code")
ts["B10"] = ("Planning so far: tracing every phase of the plan back to the brief found a missing submission item "
             "(GitLab Reporter access for reviewers) before any code was written")
ts["B11"] = ("Planning so far: the first project plan mixed setup with building, had vague Phase 3 tasks and left the "
             "kickoff deck and this workbook to week 4. Caught by my review, not by the AI")
ts["B8"].comment = Comment("No code written yet. Fill in from week 1 onwards.", "Claude Code")

# ---------- Decision Log ----------
decisions = [
    ("How the chatbot answers questions that need both documents and tables (ADR-0001)",
     "A) Agent works out everything from raw tables; B) Copy policy rules into reference tables; C) Hybrid: gold tables hold derived facts, rules come from the documents at question time",
     "C keeps the rule cited from its document page, keeps Genie's SQL simple, and generalises to unseen questions. Status: Proposed, awaiting my review",
     "C (hybrid)", "Pending"),
    ("Tech stack choices the brief leaves open",
     "Bronze/silver/gold vs bronze/gold; vector-only vs hybrid search; separate tool code per app vs one shared tools package",
     "Data is clean, so no silver layer; hybrid search matches exact terms like SKUs and 'Class I'; one shared package means tool logic is written and tested once",
     "Bronze + gold, hybrid search, shared larkmoor_tools package", "Yes"),
    ("Add a week-1 task to connect Claude Code to the Databricks workspace",
     "No direct connection (work only through CI); connect locally with CLI OAuth + Databricks managed MCP servers",
     "Claude Code needs to see the schema, run read-only SQL and test Genie and retrieval while building. CI still does every deploy",
     "Not in the AI's plan; once asked, the AI added a dev-only rule: no local bundle deploy", "No"),
    ("Order of work: configuration first, then build",
     "AI's week-1 'Foundations' mixing CI setup, pipeline and PDF parsing; Phase 1 = setup only, Phase 2 = tables, PDF parsing and agents",
     "Building depends on working credentials, schema access and CI. Parsing must run inside Databricks, so it cannot start before setup is done",
     "Week-1 Foundations covering setup and building together", "No"),
    ("Keep a separate parsed-documents table before chunking",
     "Go straight from ai_parse_document to the chunk table; keep docs_parsed as an intermediate table",
     "The brief requires only the chunk table. docs_parsed is kept as optional because it helps debug the scanned doc 08",
     "Optional intermediate docs_parsed table", "Yes"),
    ("How detailed Phase 3 (quality) should be",
     "Short bullet list; numbered tasks with outputs and measurable targets",
     "The bullets were not specific enough to act on. Separate tasks for eval set, scoring, tuning, dashboard, access and smoke test make progress checkable",
     "Bullet list (first draft), then the task table when asked", "Partly"),
    ("Phase 4 shape and timing of deliverables",
     "Week-4 bullet list; deliverables table mapped to brief sections 9 and 11, with the deck and workbook started earlier",
     "Mapping to the brief found missing GitLab Reporter access. The kickoff deck is drafted in week 2 and this workbook is updated daily from week 1, so neither is rebuilt from memory",
     "Proposed the fixes after I asked where each task came from in the brief", "Partly"),
]
dl = wb["Decision Log"]
for i, row in enumerate(decisions, start=2):
    for j, v in enumerate(row, start=1):
        dl.cell(i, j, v)

wb.save(dst)
print(f"Time Log rows: {last - 1}, decisions: {len(decisions)} -> {dst}")
