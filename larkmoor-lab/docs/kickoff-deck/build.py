"""Larkmoor sales assistant: kickoff deck for Larkmoor leadership (project plan task 4.6). The build script is the
deck's source of truth: never hand-edit the pptx; change this file and rebuild.

    $PY build.py [--out kickoff-deck.pptx] [--theme ~/.claude/skills/deck/themes/neutral.json]
    $PY ~/.claude/skills/deck/gates/run_all.py --deck kickoff-deck.pptx
    $PY ~/.claude/skills/deck/scripts/render.py kickoff-deck.pptx         # then read every slide

Eight slides, few words, one visual each (user brief 2026-12-14). Every figure comes from the repo's documents:
docs/PRD.md, docs/SAD.md, docs/project-plan.md, tests/eval/expected_answers.json and the CI checks they cite.
Larkmoor Foods is fictional; the look is the kit's quiet neutral theme (user choice).
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

SKILL = Path("~/.claude/skills/deck").expanduser()
sys.path.insert(0, str(SKILL / "kit"))

from deckkit import arch, charts, compose, devices, package, prims, stacks, tag  # noqa: E402
from deckkit.canvas import WIDE, Box  # noqa: E402
from deckkit.glyphs import glyph  # noqa: E402
from deckkit.text import Para, Run, need_height, textbox, title, title_runs  # noqa: E402
from deckkit.theme import Theme  # noqa: E402
from pptx import Presentation  # noqa: E402

C = WIDE.content            # x 0.50, y 0.90, w 12.40, h 5.99
GAP = 0.40
DECK_TITLE = "Larkmoor sales assistant: kickoff"
DATE = "2026-12-14"         # the package date: fixed, so a rebuild is byte-identical (gate P21)
DBX = lambda part: stacks.mark("databricks", part)  # noqa: E731


def blank(prs):
    return prs.slides.add_slide(prs.slide_layouts[0])


def para(text, role="ink", size=11.0, bold=False, align="left", before=0.0):
    return Para((Run(text, role, bold=bold, size=size),), space_before=before, align=align)


def label(s, box, text, th, name, *, role="ink-deep", size=13.0, bold=True, align="left", background="paper",
          anchor="top"):
    return textbox(s, box, [para(text, role, size, bold, align)], name, th, anchor=anchor, background=background)


# ------------------------------------------------------------------------------------------------ 1 cover

def cover(prs, th):
    fill = {
        "slot.kicker": "Kickoff · Larkmoor Foods",
        "slot.headline": [Para(title_runs("One question across documents and sales data",
                                          ("One question",)))],
        "slot.label": "Larkmoor sales assistant, for the commercial leadership team",
        "slot.date": "December 2026",
        "slot.motif.1.icon": "file-text", "slot.motif.1.label": "10 documents",
        "slot.motif.2.icon": "database", "slot.motif.2.label": "Sales data",
        "slot.motif.3.icon": "message-square", "slot.motif.3.label": "A question",
        "slot.motif.hub.icon": "sparkles", "slot.motif.hub.label": "Cited answer",
    }
    devices.place(prs, "DL32", fill, theme=th, archetype="cover")


# ------------------------------------------------------------------------------------------------ 2 problem

def problem(prs, th, numbers):
    s = blank(prs)
    tag.tag(s, "problem-framing", "stat-band-manual-chain")
    title(s, "The most valuable questions need documents and data together",
          keywords=("documents and data together",), canvas=WIDE, theme=th)
    stats = [("10", "business documents: policies, contracts, research", "measured"),
             ("165,984", "weekly sales rows, Jan 2025 to Sep 2026", "measured"),
             ("4 of 12", "example questions need both sources", "measured"),
             ("1", "scanned PDF with no text layer", "measured")]
    band_h = 2.00
    names = compose.stat_band(s, Box(C.x, C.y, C.w, band_h), stats, name="stat", theme=th)
    numbers.update({n: {"value": v, "kind": k} for n, (v, _l, k) in zip(names, stats)})
    top = C.y + band_h + 0.45
    label(s, Box(C.x, top, C.w, 0.32), "Today, one cross-source question is answered by hand, every week", th,
          "chain.head")
    compose.stage_chain(s, Box(C.x, top + 0.50, C.w, C.b - top - 0.50), [
        ("Find", "file-search", "Find the rule", "Read the policy PDF for the limit"),
        ("Export", "file-spreadsheet", "Export the data", "Pull sales and promotions tables"),
        ("Compare", "calculator", "Compare by hand", "Match rows in a spreadsheet"),
        ("Answer", "circle-alert", "Answer, unsourced", "No citation, redone next week")],
        facts=[[("Source", "10 PDFs")], [("Source", "5 tables")], [("Tool", "Spreadsheet")], [("Cited", "No")]],
        glyph_pt=0.70, name="chain", theme=th)


# ------------------------------------------------------------------------------------------------ 3 product

def product(prs, th):
    s = blank(prs)
    tag.tag(s, "offering-pillars", "icon-cards-foundation")
    title(s, "Four ways in, all on one governed data foundation", keywords=("Four ways in",), canvas=WIDE, theme=th)
    who = ["Commercial analysts", "Power analysts in Claude", "Analysts and leadership", "Leadership"]
    cols = C.split_cols(4, 0.20)
    for i, (c, w) in enumerate(zip(cols, who), 1):
        prims.pill(s, Box(c.x, C.y, c.w, 0.36), w, fill="card", name="who.%d" % i, theme=th)
        prims.connect(s, (c.cx, C.y + 0.40), (c.cx, C.y + 0.72), name="who.%d.arrow" % i, theme=th)
    foot = compose.icon_cards(s, Box(C.x, C.y + 0.78, C.w, 2.30), [
        ("message-square", "Chat assistant", "Plain-English answers, every fact cited"),
        ("terminal", "Tools in Claude", "The same search and data, over MCP"),
        ("table", "Genie space", "Ask the sales tables, see the SQL"),
        ("layout-dashboard", "Dashboard", "Net revenue and promotions, filtered")],
        fill="accent", glyph_pt=0.70, spread=True, name="ways", theme=th)
    for i, c in enumerate(cols, 1):
        prims.connect(s, (c.cx, foot + 0.08), (c.cx, foot + 0.48), name="ways.%d.down" % i, theme=th)
    label(s, Box(C.x, foot + 0.56, C.w, 0.30), "All four share one foundation", th, "base.head", size=12)
    base = Box(C.x, foot + 0.98, C.w, C.b - foot - 0.98)
    prims.block(s, base, fill="ink-deep", name="base", theme=th)
    parts = [("database", "Unity Catalog", "one governed schema"),
             ("files", "10 documents", "parsed, chunked, indexed"),
             ("layers", "5 gold tables", "revenue, promotions, rebates"),
             ("book-open", "One ontology", "Larkmoor's vocabulary"),
             ("git-merge", "CI only", "tested, then deployed")]
    inner = base.inset(0.25, 0.22)
    for i, (g, h, b) in enumerate(parts, 1):
        c = inner.split_cols(5, 0.20)[i - 1]
        paras = [para(h, "paper", 12.5, True, "center"), para(b, "paper", 10.5, align="center", before=2)]
        th_ = need_height(paras, c.w, th)
        stack = 0.50 + 0.14 + th_
        y0 = c.y + (c.h - stack) / 2
        glyph(s, g, Box(c.cx - 0.25, y0, 0.50, 0.50), role="paper", shape_name="base.%d.icon" % i, theme=th)
        textbox(s, Box(c.x, y0 + 0.64, c.w, th_), paras, "base.%d.text" % i, th, background="ink-deep", anchor="top")


# ------------------------------------------------------------------------------------------------ 4 ontology

def ontology(prs, th):
    s = blank(prs)
    tag.tag(s, "input-process-output", "translation-rows-core")
    title(s, "One business vocabulary turns everyday words into exact answers",
          keywords=("One business vocabulary",), canvas=WIDE, theme=th)
    rows = [("Northline", "Distributor D01, including Online North"),
            ("revenue, sales", "Net revenue, after promotional discounts"),
            ("Q2 FY2026", "Weeks starting April to June 2026"),
            ("max discount", "Doc 02 §3.1, p. 2: read and cited there"),
            ("competitor share", "Out of scope: decline, never guess")]
    lw, cw = 3.30, 3.30
    rw = C.w - lw - cw - 2 * 0.95
    lx, cx_, rx = C.x, C.x + lw + 0.95, C.x + lw + 0.95 + cw + 0.95
    label(s, Box(lx, C.y, lw, 0.30), "What people say", th, "say.head")
    label(s, Box(rx, C.y, rw, 0.30), "What the assistant uses", th, "use.head")
    top = C.y + 0.50
    rg = 0.20
    rh = (C.b - top - (len(rows) - 1) * rg) / len(rows)
    core = Box(cx_, top, cw, len(rows) * rh + (len(rows) - 1) * rg)
    prims.block(s, core, fill="accent", name="core", theme=th)
    ci = core.inset(0.28, 0.28)
    glyph(s, "book-open", Box(ci.x, ci.y, 0.50, 0.50), role="on-accent", shape_name="core.icon", theme=th)
    head = [para("The ontology", "on-accent", 16, True),
            para("One file of names, metrics, periods and rule pointers", "on-accent", 11, before=4)]
    hh = need_height(head, ci.w, th)
    textbox(s, Box(ci.x, ci.y + 0.66, ci.w, hh), head, "core.text", th, background="accent", anchor="top")
    foot = [para("Points to rules, never copies their values", "on-accent", 11, True)]
    fh = need_height(foot, ci.w, th)
    textbox(s, Box(ci.x, ci.b - fh, ci.w, fh), foot, "core.foot", th, background="accent", anchor="top")
    feeds = [("table", "Genie synonyms"), ("chart-column", "Metric view"), ("tag", "Document tags"),
             ("message-square", "Chatbot prompt")]
    fy0, fy1 = ci.y + 0.66 + hh + 0.25, ci.b - fh - 0.25
    textbox(s, Box(ci.x, fy0, ci.w, 0.26), [para("Feeds", "on-accent", 10.5, True)], "core.feeds", th,
            background="accent", anchor="top")
    step = (fy1 - fy0 - 0.36) / len(feeds)
    for k, (g, t) in enumerate(feeds, 1):
        y = fy0 + 0.36 + (k - 1) * step
        glyph(s, g, Box(ci.x, y + (step - 0.30) / 2, 0.30, 0.30), role="on-accent", shape_name="core.%d.icon" % k,
              theme=th)
        textbox(s, Box(ci.x + 0.44, y, ci.w - 0.44, step), [para(t, "on-accent", 11.5)], "core.%d" % k, th,
                background="accent", anchor="middle")
    for i, (say, use) in enumerate(rows, 1):
        y = top + (i - 1) * (rh + rg)
        prims.card(s, Box(lx, y, lw, rh), fill="card", line=None, name="say.%d.card" % i, theme=th)
        textbox(s, Box(lx + 0.18, y, lw - 0.36, rh), [para(say, "ink-deep", 12, True)], "say.%d" % i, th,
                background="card", anchor="middle")
        prims.connect(s, (lx + lw + 0.08, y + rh / 2), (cx_ - 0.08, y + rh / 2), name="say.%d.arrow" % i, theme=th)
        prims.connect(s, (core.r + 0.08, y + rh / 2), (rx - 0.08, y + rh / 2), name="use.%d.arrow" % i, theme=th)
        prims.card(s, Box(rx, y, rw, rh), fill="paper", line="rule-strong", name="use.%d.card" % i, theme=th)
        textbox(s, Box(rx + 0.18, y, rw - 0.36, rh), [para(use, "ink", 11)], "use.%d" % i, th,
                background="paper", anchor="middle")


# ------------------------------------------------------------------------------------------------ 5 architecture

def architecture(prs, th):
    s = blank(prs)
    tag.tag(s, "layered-architecture", "l0-house")
    title(s, "Everything runs inside Databricks and is deployed only by CI",
          keywords=("deployed only by CI",), canvas=WIDE, theme=th)
    d = arch.Diagram("house", l0=True, grid=(3, 1), weights=[1.15, 10.0, 1.35], icon=0.42, head_air=0.12)
    d.group("src", "region", "Sources", at=(0, 0, 1, 1), grid=(1, 2))
    d.node("pdf", "glyph:files", "10 PDFs", group="src", at=(0, 0))
    d.node("csv", "glyph:file-spreadsheet", "5 sales tables", group="src", at=(0, 1))
    d.group("users", "region", "People", at=(2, 0, 1, 1), grid=(1, 3))
    d.node("u1", "glyph:users", "Commercial team", group="users", at=(0, 0))
    d.node("u2", "glyph:monitor", "Analysts in Claude", group="users", at=(0, 1))
    d.node("u3", "glyph:building", "Leadership", group="users", at=(0, 2))
    d.group("plat", "boundary", "Databricks workspace · catalog ai_workshop, one schema", at=(1, 0, 1, 1),
            grid=(4, 4), weights=[1.2, 1.2, 1.2, 1.4], row_gap=[0.04, 0.04, 0.04])
    d.group("ingest", "region", "Prepare", parent="plat", at=(0, 0, 1, 3), grid=(1, 3))
    d.node("pipe", DBX("lakeflow pipeline"), "Lakeflow pipeline", group="ingest", at=(0, 0))
    d.node("parse", DBX("document parse"), "Document parsing", group="ingest", at=(0, 1))
    d.node("chunk", DBX("lakeflow job"), "Chunking job", group="ingest", at=(0, 2))
    d.group("store", "region", "Govern", parent="plat", at=(1, 0, 1, 3), grid=(1, 3))
    d.node("uc", DBX("unity catalog"), "Unity Catalog", group="store", at=(0, 0), size=0.56)
    d.node("vol", DBX("volume"), "Raw files volume", group="store", at=(0, 1))
    d.node("delta", DBX("delta table"), "Gold tables, ontology", group="store", at=(0, 2))
    d.group("ask", "region", "Find and ask", parent="plat", at=(2, 0, 1, 3), grid=(1, 3))
    d.node("search", DBX("ai search"), "AI Search", group="ask", at=(0, 0))
    d.node("genie", DBX("genie agent"), "Genie space", group="ask", at=(0, 1))
    d.node("wh", DBX("sql warehouse"), "SQL warehouse", group="ask", at=(0, 2))
    d.group("serve", "region", "Serve", parent="plat", at=(3, 0, 1, 3), grid=(2, 2))
    d.node("chat", DBX("databricks app"), "Chat app", group="serve", at=(0, 0))
    d.node("claude", DBX("claude"), "Claude", group="serve", at=(1, 0))
    d.node("mcp", DBX("mcp server"), "MCP server", group="serve", at=(0, 1))
    d.node("dash", DBX("ai/bi dashboard"), "Dashboard", group="serve", at=(1, 1))
    d.group("band", "band", "Delivery and checks", parent="plat",
            at=(0, 3, 4, 1), grid=(4, 1))
    d.node("gha", "vendor:onprem/ci/github-actions", "GitHub Actions", group="band", at=(0, 0), caption="right",
           size=0.34)
    d.node("bundle", DBX("bundle"), "Bundles", group="band", at=(1, 0), caption="right", size=0.34)
    d.node("mlflow", DBX("mlflow"), "MLflow traces", group="band", at=(2, 0), caption="right", size=0.34)
    d.node("py", DBX("python"), "Live checks", group="band", at=(3, 0), caption="right", size=0.34)
    d.render(s, C, th, name="l0")


# ------------------------------------------------------------------------------------------------ 6 proof

def proof(prs, th, numbers):
    s = blank(prs)
    tag.tag(s, "deep-dive", "stat-band-bullets-trace")
    title(s, "All 13 test questions answered correctly, each with its source",
          keywords=("answered correctly",), canvas=WIDE, theme=th)
    stats = [("13 of 13", "answered correctly by the deployed app", "measured"),
             ("100%", "of answers cite a document page or table", "measured"),
             ("39", "questions in the wider test set, next", "measured")]
    band_h = 1.40
    names = compose.stat_band(s, Box(C.x, C.y, C.w, band_h), stats, name="stat", theme=th)
    numbers.update({n: {"value": v, "kind": k} for n, (v, _l, k) in zip(names, stats)})
    top = C.y + band_h + 0.40
    left = Box(C.x, top, 6.60, C.b - top)
    rail = Box(left.r + GAP, top, C.r - left.r - GAP, C.b - top)
    label(s, Box(left.x, left.y, left.w, 0.30), "Slowest answer by question type, seconds (tick = target)", th,
          "time.head")
    charts.bullet(s, Box(left.x, left.y + 0.45, left.w, left.h - 0.45), [
        charts.Row("Documents only", 7, 20), charts.Row("Tables only", 22, 20),
        charts.Row("Both together", 32, 45), charts.Row("Out of scope", 2, 20)],
        scale_max=50, subject="Tables only", fmt="{:,.0f} s", kind="measured", name="time", theme=th)
    label(s, Box(rail.x, rail.y, rail.w, 0.30), "One question, start to finish", th, "trace.head")
    icons_ = ["message-square", "file-text", "database", "circle-check"]
    steps = [("Ask", "What rebate does Northline earn for Q2 FY2026?"),
             ("Rule", "Doc 04 §4.2: 2.0% tier from $2.0M"),
             ("Data", "Northline volume $2,393,649.38"),
             ("Answer", "$47,872.99, both sources cited")]
    y = rail.y + 0.45
    sh = (rail.b - y - 0.12 * 3) / 4
    for i, (k, t) in enumerate(steps, 1):
        b = Box(rail.x, y, rail.w, sh)
        fill = "accent" if i == 4 else "card"
        prims.block(s, Box(b.x, b.y, 1.10, b.h), fill=fill if i == 4 else "ink-strong", name="trace.%d.tab" % i,
                    theme=th)
        textbox(s, Box(b.x + 0.05, b.y + 0.05, 1.00, b.h - 0.10), [para(k, "paper" if i < 4 else "on-accent", 12, True, "center")],
                "trace.%d.key" % i, th, background="ink-strong" if i < 4 else "accent", anchor="middle")
        prims.card(s, Box(b.x + 1.16, b.y, b.w - 1.16, b.h), fill="card", line=None, name="trace.%d.card" % i,
                   theme=th)
        glyph(s, icons_[i - 1], Box(b.x + 1.30, b.y + (b.h - 0.34) / 2, 0.34, 0.34), role="accent",
              shape_name="trace.%d.icon" % i, theme=th)
        textbox(s, Box(b.x + 1.76, b.y, b.w - 1.90, b.h), [para(t, "ink-deep", 11, i == 4)], "trace.%d" % i, th,
                background="card", anchor="middle")
        if i < 4:
            prims.connect(s, (b.x + 0.55, b.b + 0.01), (b.x + 0.55, b.b + 0.11), name="trace.%d.next" % i, theme=th)
        y += sh + 0.12


# ------------------------------------------------------------------------------------------------ 7 plan

PHASES = [  # name, start, end, state
    ("0 Plan", date(2026, 12, 4), date(2026, 12, 5), "done"),
    ("1 Set up", date(2026, 12, 5), date(2026, 12, 6), "done"),
    ("2 Build", date(2026, 12, 6), date(2026, 12, 11), "done"),
    ("3 Quality", date(2026, 12, 14), date(2026, 12, 25), "waiting"),
    ("4 Hand over", date(2026, 12, 14), date(2027, 1, 1), "active")]
MILESTONES = [("M0, M1 Ready", date(2026, 12, 5)), ("M2 Slice live", date(2026, 12, 10)),
              ("M3 Complete", date(2026, 12, 25)), ("M4 Submit", date(2027, 1, 1))]
STATE = {"done": ("accent", "on-accent", "Done"), "active": ("ink-strong", "paper", "Under way"),
         "waiting": ("hairline-soft", "ink-deep", "Waits for access")}


def plan(prs, th):
    s = blank(prs)
    tag.tag(s, "gantt", "phase-bars-dated-milestones")
    title(s, "Three of five milestones reached, the rest wait for workspace access",
          keywords=("Three of five",), canvas=WIDE, theme=th)
    lab_w = 1.70
    grid = Box(C.x + lab_w, C.y + 0.55, C.w - lab_w, 4.00)
    d0, d1 = date(2026, 12, 4), date(2027, 1, 1)
    span = (d1 - d0).days

    def x(d):
        return grid.x + grid.w * (d - d0).days / span

    weeks = [("Week 1", date(2026, 12, 4)), ("Week 2", date(2026, 12, 11)), ("Week 3", date(2026, 12, 18)),
             ("Week 4", date(2026, 12, 25))]
    for i, (w, d) in enumerate(weeks, 1):
        wx = x(d)
        nxt = x(weeks[i][1]) if i < len(weeks) else grid.r
        textbox(s, Box(wx + 0.08, C.y, nxt - wx - 0.16, 0.45),
                [para(w, "ink-deep", 12, True), para("from %s" % d.strftime("%-d %b"), "ink-muted", 10)],
                "week.%d" % i, th, anchor="top")
        prims.hairline(s, (wx, C.y), (wx, grid.b), role="hairline", name="week.%d.rule" % i, theme=th)
    rh = grid.h / len(PHASES)
    for i, (n, a, b, st) in enumerate(PHASES, 1):
        y = grid.y + (i - 1) * rh
        label(s, Box(C.x, y, lab_w - 0.15, rh), n, th, "phase.%d.name" % i, size=12, anchor="middle")
        fill, ink, word = STATE[st]
        prims.rect(s, Box(grid.x - 0.06, y + 0.05, grid.w + 0.06, rh - 0.10), fill="card", name="phase.%d.lane" % i, theme=th)
        bx = Box(x(a) + 0.02, y + rh * 0.20, max(x(b) - x(a), 0.30) - 0.08, rh * 0.60)
        prims.block(s, bx, fill=fill, name="phase.%d.bar" % i, theme=th)
        if bx.w > 1.6:
            textbox(s, bx.inset(0.12, 0.0), [para(word, ink, 10.5, True)], "phase.%d.state" % i, th,
                    background=fill, anchor="middle")
    today = x(date(2026, 12, 14))
    prims.connect(s, (today, grid.y - 0.05), (today, grid.b), head="none", dash="dash", role="ink-muted",
                  name="today.line", theme=th)
    textbox(s, Box(today - 0.80, grid.b + 0.04, 1.60, 0.28), [para("Today, 14 Dec", "ink-deep", 10, True, "center")],
            "today.label", th, anchor="top")
    ry = grid.b + 0.45
    label(s, Box(C.x, ry, lab_w - 0.15, 0.30), "Milestones", th, "ms.head", size=12)
    seen = {}
    for i, (n, d) in enumerate(MILESTONES, 1):
        reached = d <= date(2026, 12, 14)
        mx = x(d)
        k = seen.get(d, 0)
        seen[d] = k + 1
        dy = ry + k * 0.62
        mx = min(mx, C.r - 0.16)
        glyph(s, "flag", Box(mx - 0.15, dy - 0.02, 0.30, 0.30), role="accent" if reached else "ink-muted",
              shape_name="ms.%d.icon" % i, theme=th)
        sub = d.strftime("%-d %b") if reached else "planned"
        if reached:
            bx, al = Box(mx + 0.20, dy - 0.04, 1.50, 0.56), "left"
        else:
            w = 1.30 if i == len(MILESTONES) else 1.50
            bx, al = Box(mx - 0.20 - w, dy - 0.04, w, 0.56), "right"
        textbox(s, bx, [para(n, "ink-deep", 11, True, al), para(sub, "ink-muted", 10, align=al)], "ms.%d" % i, th,
                anchor="top")
    ky = C.b - 0.30
    kx = C.x
    for i, st in enumerate(("done", "active", "waiting"), 1):
        fill, _ink, word = STATE[st]
        prims.rect(s, Box(kx, ky + 0.06, 0.18, 0.18), fill=fill, name="key.%d.swatch" % i, theme=th)
        textbox(s, Box(kx + 0.28, ky, 1.80, 0.30), [para(word, "ink", 10.5)], "key.%d" % i, th, anchor="top")
        kx += 2.20


# ------------------------------------------------------------------------------------------------ 8 risks

RISKS = [  # n, short name, likelihood 0..2, impact 0..2, mitigation
    (1, "Workspace access stays off", 2, 2, "Work continues locally, extension if needed"),
    (2, "GitHub not accepted for GitLab", 0, 2, "Confirm with the organisers before submission"),
    (3, "Wrong SQL on new cross-source questions", 1, 2, "Rules from documents, facts pre-computed, test set"),
    (4, "Retrieval misses a product", 1, 2, "Tables kept whole in one chunk, tested"),
    (5, "Table answers over 20 s", 2, 1, "Tune Genie and the prompt in Phase 3"),
    (6, "Dashboard fails to render", 1, 1, "Checked automatically on the first deploy")]


def risks(prs, th):
    s = blank(prs)
    tag.tag(s, "prioritization-matrix", "risk-heat-grid-asks")
    title(s, "Six risks to watch, and three decisions needed to finish",
          keywords=("three decisions",), canvas=WIDE, theme=th)
    gw = 5.40
    ax_w = 0.80
    grid = Box(C.x + ax_w, C.y + 0.10, gw, 4.80)
    cw, ch = grid.w / 3, grid.h / 2
    prims.rect(s, grid, fill="card", name="grid.bg", theme=th)
    for li, ii in ((2, 2), (1, 2), (2, 1)):
        b = Box(grid.x + li * cw + 0.04, grid.y + (2 - ii) * ch + 0.04, cw - 0.08, ch - 0.08)
        prims.rect(s, b, fill="accent-wash" if (li, ii) != (2, 2) else "accent-tint",
                   name="state.hot.%d%d" % (li, ii), theme=th)
    for k in (1, 2):
        prims.hairline(s, (grid.x + k * cw, grid.y), (grid.x + k * cw, grid.b), role="hairline-soft",
                       name="grid.v%d" % k, theme=th)
    prims.hairline(s, (grid.x, grid.y + ch), (grid.r, grid.y + ch), role="hairline-soft", name="grid.h1", theme=th)
    for j, t in enumerate(("Low", "Medium", "High")):
        textbox(s, Box(grid.x + j * cw, grid.b + 0.06, cw, 0.28), [para(t, "ink-muted", 10, align="center")],
                "xtick.%d" % j, th, anchor="top")
        if j:
            textbox(s, Box(C.x, grid.y + (2 - j) * ch, ax_w - 0.08, ch), [para(t, "ink-muted", 10, align="center")],
                    "ytick.%d" % j, th, anchor="middle")
    label(s, Box(grid.x, grid.b + 0.36, grid.w, 0.28), "Likelihood", th, "xaxis", size=11, align="center")
    label(s, Box(C.x, grid.y, ax_w - 0.08, 0.28), "Impact", th, "yaxis", size=11, align="center")
    cells: dict = {}
    for n, _name, li, ii, _m in RISKS:
        cells.setdefault((li, ii), []).append(n)
    for (li, ii), ns in cells.items():
        cx = grid.x + li * cw + cw / 2
        cy = grid.y + (2 - ii) * ch + ch / 2
        d = 0.44
        tot = len(ns) * d + (len(ns) - 1) * 0.14
        for k, n in enumerate(ns):
            prims.disc(s, Box(cx - tot / 2 + k * (d + 0.14), cy - d / 2, d, d), n, fill="accent",
                       name="risk.%d.disc" % n, theme=th)
    rail = Box(grid.r + 0.55, C.y, C.r - grid.r - 0.55, C.h)
    paras = []
    for k, (n, nm, _l, _i, m) in enumerate(RISKS):
        paras.append(Para((Run("%d  %s" % (n, nm), "ink-deep", bold=True, size=11.5),), space_before=6 if k else 0))
        paras.append(para(m, "ink-muted", 10.5, before=1))
    label(s, Box(rail.x, rail.y + 0.30, rail.w, 0.30), "Risk register", th, "key.head", size=13)
    h = need_height(paras, rail.w, th)
    textbox(s, Box(rail.x, rail.y + 0.70, rail.w, h), paras, "key", th, anchor="top")
    top = rail.y + 0.70 + h + 0.30
    asks = [("Restore access", "to the Databricks workspace"),
            ("Confirm GitHub", "is accepted in place of GitLab"),
            ("Approve access", "for reviewers to apps, Genie, dashboard")]
    ab = Box(rail.x, top, rail.w, rail.b - top)
    prims.block(s, ab, fill="ink-deep", name="asks", theme=th)
    inner = ab.inset(0.22, 0.16)
    textbox(s, Box(inner.x, inner.y, inner.w, 0.30), [para("Decisions needed", "paper", 12.5, True)], "asks.head",
            th, background="ink-deep", anchor="top")
    rows_ = Box(inner.x, inner.y + 0.40, inner.w, inner.h - 0.40)
    rh_ = rows_.h / len(asks)
    for k, ((h1, b1), g) in enumerate(zip(asks, ("key-round", "git-branch", "user-check")), 1):
        y = rows_.y + (k - 1) * rh_
        glyph(s, g, Box(rows_.x, y + (rh_ - 0.30) / 2, 0.30, 0.30), role="paper", shape_name="asks.%d.icon" % k,
              theme=th)
        textbox(s, Box(rows_.x + 0.44, y, rows_.w - 0.44, rh_),
                [Para((Run(h1 + " ", "paper", bold=True, size=11), Run(b1, "paper", size=11)))],
                "asks.%d" % k, th, background="ink-deep", anchor="middle")


def main() -> int:
    ap = argparse.ArgumentParser()
    here = Path(__file__).resolve().parent
    ap.add_argument("--out", default=str(here / "kickoff-deck.pptx"))
    ap.add_argument("--theme", default=str(SKILL / "themes" / "neutral.json"))
    a = ap.parse_args()
    th = Theme.load(a.theme)
    prs = Presentation(str(SKILL / "kit" / "assets" / "base-wide.pptx"))
    prims.bind(th)
    numbers: dict = {}
    cover(prs, th)
    problem(prs, th, numbers)
    product(prs, th)
    ontology(prs, th)
    architecture(prs, th)
    proof(prs, th, numbers)
    plan(prs, th)
    risks(prs, th)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    sha = package.save(prs, out, title=DECK_TITLE, theme=th,
                       manifest={"numbers": numbers, "charts": charts.records(prs)}, overwrite=True, date=DATE)
    print("OK %s sha256 %s" % (out, sha[:12]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
