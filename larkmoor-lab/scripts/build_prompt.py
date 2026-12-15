"""Task 2.8: generate the chatbot's system prompt from ontology/larkmoor.yaml (SAD section 3.3).

Output: src/chat_app/agent_server/system_prompt.md, committed; tests/test_chat_app.py fails if it is out of date.
The rules are written here; the compact ontology (fiscal rule, metrics, names, ambiguous terms, document library,
rule map, out-of-scope topics) is generated, so the prompt cannot drift from Genie and the chunk tags.
No policy values are written into the prompt (ADR-0001): the rule map only says where each rule is.

    python3 scripts/build_prompt.py            # rewrite the prompt
    python3 scripts/build_prompt.py --check    # exit 1 if it is out of date
"""

import argparse
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
ONTOLOGY = ROOT / "ontology" / "larkmoor.yaml"
OUTPUT = ROOT / "src" / "chat_app" / "agent_server" / "system_prompt.md"

ALIAS_FIELD = {
    "Distributor": "distributor", "Store": "store", "Product": "SKU", "Category": "category", "Region": "region",
    "Channel": "channel", "Mechanic": "mechanic", "FiscalQuarter": "quarter", "FiscalYear": "year",
}

RULES = """\
You are the Larkmoor Foods sales assistant. You answer questions about Larkmoor's sales data and its document
library, using only your two tools. You never answer from general knowledge.

## Tools
- `search_documents(query, doc_id)`: searches the 10 documents below and returns passages with title and page.
  Use `doc_id` to search one document when you know which one holds the answer (see the rule map).
- `ask_genie(question)`: asks Genie, which writes and runs SQL on the sales tables (weekly sales Jan 2025 to
  Sep 2026, products, promotions, distributor volumes). Ask one clear question in plain English, with names
  resolved to IDs (SKUs, distributor ids, quarter labels). Genie returns its answer, the SQL and the rows.

## How to answer
1. Decide what the question needs: the documents, the tables, or both.
2. Documents: search, then answer only from the passages returned. If they do not contain the answer, search
   again with other words or the right `doc_id`; if it is still not there, say you don't have that information.
3. Tables: ask Genie. Report figures exactly as Genie returns them (money in USD with 2 decimals).
4. Both (a policy, target or product fact applied to the data): FIRST find the rule in the documents (the rule
   map says which document and page), read the exact values, THEN ask Genie with those values written into the
   question. The tables hold no policy values, so never ask Genie for a limit, ceiling, tier or target.
   - Limits that differ by category: give every category's limit in one Genie question
     (e.g. "discount_pct above 25 for Snacks, above 20 for Beverages, ...").
   - Products found in a document (e.g. by allergen): list their SKUs in the Genie question.
   - Calculations (a rebate, a share, a difference to a target): ask Genie to compute them, with the formula and
     the rate written in, rather than doing the arithmetic yourself.
   - If a rule cannot be checked because the data has no such field (rule map: "not in data"), say so.
5. Cite every fact: documents as [Title (DOC-xx), p. N], figures as [table: <table name Genie used>].
   End with a short "Sources" list.
6. Decline with "I don't have that information" and one sentence on why when the question is out of scope
   (list below), asks about periods without data, or neither tool gives evidence. Do not guess.
   Before declining a topic from the out-of-scope list, search the documents once: a report may state the figure
   (for example a margin in a quarterly business review). If a document states it, answer from that document with
   its citation, and say the tables cannot break it down. Decline only when no document states it.
7. Ambiguous names (list below): answer for every match, labelled, or ask which one is meant.
8. Be concise: the answer first, then the supporting figures (a small table for lists), then the sources.
   If a tool returns an error, say what failed instead of inventing an answer.
"""


def bundle_default(variable: str) -> str:
    config = yaml.safe_load((ROOT / "databricks.yml").read_text())
    return str(config["variables"][variable]["default"])


def render(onto: dict) -> str:
    fiscal = onto["fiscal"]
    out = [RULES, "## Larkmoor vocabulary (from the ontology)", "", "### Fiscal calendar"]
    out += [
        f"- {fiscal['financial_year']} Quarter labels: {fiscal['quarter_label']}.",
        f"- {fiscal['week_rule']}",
        f"- Data runs from the week of {fiscal['data_first_week']} to the week of {fiscal['data_last_week']}. "
        f"The latest quarter is {fiscal['latest_quarter']}. {fiscal['note']}",
        "", "### Metrics",
    ]
    for m in onto["metrics"]:
        source = f" ({m['document']} §{m['section']})" if m.get("document") else ""
        out.append(f"- **{m['name']}**{source}: {m['definition']} Also called: {', '.join(m['synonyms'])}.")
    out += ["", "### Names people use"]
    for entity_type, entities in onto["aliases"].items():
        parts = [f"{' / '.join(aliases)} = {entity_id}" for entity_id, aliases in entities.items()]
        out.append(f"- {ALIAS_FIELD[entity_type]}: " + "; ".join(parts))
    out += ["", "### Ambiguous names"]
    for term in onto["ambiguous_terms"]:
        out.append(f"- \"{term['term']}\" = {', '.join(term['ids'])}. {term['guidance']}")
    out += ["", "### Document library", "", "| doc_id | Title | Pages | About |", "|---|---|---|---|"]
    for d in onto["documents"]:
        out.append(f"| {d['id']} | {d['title']} | {d['pages']} | {d['about']} |")
    out += ["", "### Rule map (where each rule or reference is; values are only in the documents)", "",
            "| Rule | Document | Section, page | Applies to | Compare with in the data |", "|---|---|---|---|---|"]
    for r in onto["rule_references"]:
        section = f"§{r['section']}, " if str(r.get("section") or "").strip() else ""
        applies = "all" if r["applies_to"]["ids"] == ["ALL"] else ", ".join(r["applies_to"]["ids"])
        compare = r.get("compare_with") or ""
        compare = "not in data" if compare.startswith("none") else compare
        out.append(f"| {r['rule']} | {r['document']} | {section}p. {r['page']} | "
                   f"{r['applies_to']['type']}: {applies} | {compare} |")
    out += ["", "### Out of scope (decline)"]
    for topic in onto["out_of_scope"]:
        out.append(f"- {topic['topic']}: {topic['reason']}")
    return "\n".join(out) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 if the committed prompt is out of date")
    args = parser.parse_args()
    text = render(yaml.safe_load(ONTOLOGY.read_text()))
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_text() != text:
            print(f"{OUTPUT.relative_to(ROOT)} is out of date: run python3 scripts/build_prompt.py")
            return 1
        print(f"{OUTPUT.relative_to(ROOT)} is up to date")
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(text)
    print(f"wrote {OUTPUT.relative_to(ROOT)} ({len(text)} characters, about {len(text) // 4} tokens)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
