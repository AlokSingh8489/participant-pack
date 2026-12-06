"""Task 2.4: turn parsed documents into page-aware chunks tagged with ontology entities (SAD section 3.2).

Plain Python with no Spark, so tests/test_chunking.py runs it locally. build_chunks.py (the job) calls it.

Rules:
- A chunk never crosses a page. Elements (headings, paragraphs, tables) are packed in reading order up to
  MAX_CHARS (about 600 tokens); a split happens only between elements.
- Tables stay whole, converted from HTML to "cell | cell" rows. Only a non-table element longer than MAX_CHARS is
  cut, at word boundaries, with OVERLAP_CHARS of overlap.
- When a page is split, the next chunk starts with the tail of the previous text element (about 80 tokens of
  overlap), and every chunk carries the last section heading seen, so a chunk can be understood on its own.
- Each chunk starts with "<title> (<doc_id>), page <n>" so the embedding and the citation both know the source.
- Page headers, footers and page numbers are dropped (repeated noise such as "Larkmoor Foods | Internal").
"""

import html
import re

MAX_CHARS = 2400
OVERLAP_CHARS = 320
SKIP_TYPES = {"page_header", "page_footer", "page_number"}
HEADING_TYPES = {"title", "section_header"}

# Entity types used to tag chunks. Metrics ("sales", "volume") and relative time words ("last year") are left out:
# they say nothing about which entity a passage is about.
TAG_TYPES = {
    "Product", "Brand", "Category", "Retailer", "Region", "Channel", "Format", "Mechanic",
    "Store", "Distributor", "Promotion", "FiscalQuarter", "FiscalYear", "Document",
}
RELATIVE_SOURCES = {"yaml_alias"}  # curated FiscalQuarter / FiscalYear aliases are relative ("last quarter")
# Ambiguous terms ("peanut butter" = LM-SS-04 and LM-SS-05) are for resolving questions. Documents use full names, and
# such a term inside a longer name ("Peanut Butter Granola Bars", LM-BK-05) would tag the wrong products.
QUESTION_ONLY_SOURCES = {"yaml_ambiguous"}


def table_to_text(markup: str) -> str:
    """'<table><tr><th>A</th><td>B</td></tr>...' -> 'A | B' rows, one per line."""
    rows = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", markup, flags=re.S | re.I):
        cells = [html.unescape(re.sub(r"<[^>]+>", " ", c)).strip() for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row, flags=re.S | re.I)]
        cells = [re.sub(r"\s+", " ", c) for c in cells]
        if any(cells):
            rows.append(" | ".join(cells))
    return "\n".join(rows) if rows else html.unescape(re.sub(r"<[^>]+>", " ", markup)).strip()


def elements_from_parsed(parsed: dict) -> list:
    """[{'page', 'type', 'text'}] in reading order from ai_parse_document v2.0 output (page_id is 0-based)."""
    out = []
    for e in (parsed.get("document") or {}).get("elements") or []:
        kind = e.get("type") or "text"
        content = (e.get("content") or "").strip()
        if kind in SKIP_TYPES or not content:
            continue
        bbox = e.get("bbox") or [{}]
        page = int(bbox[0].get("page_id") or 0) + 1
        text = table_to_text(content) if kind == "table" else re.sub(r"[ \t]+", " ", content)
        out.append({"page": page, "type": kind, "text": text})
    return out


def _cut(text: str, size: int, overlap: int) -> list:
    """Cut a long text into pieces of at most `size` characters at word boundaries, with `overlap`."""
    pieces, start = [], 0
    while start < len(text):
        end = min(len(text), start + size)
        if end < len(text):
            space = text.rfind(" ", start + size // 2, end)
            end = space if space > start else end
        pieces.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return pieces


def _tail(text: str, size: int) -> str:
    if len(text) <= size:
        return text
    cut = text[-size:]
    space = cut.find(" ")
    return cut[space + 1:] if 0 <= space < size // 2 else cut


def chunk_document(doc_id: str, title: str, elements: list, max_chars: int = MAX_CHARS, overlap: int = OVERLAP_CHARS) -> list:
    """Chunks for one document: [{'chunk_id', 'doc_id', 'doc_title', 'page', 'chunk_index', 'section', 'content',
    'text', 'has_table', 'char_count'}]."""
    chunks = []
    section = None
    for page in sorted({e["page"] for e in elements}):
        parts = []  # (text, is_table) for the chunk being built; may start with overlap carried from the last chunk
        has_new = False  # True once parts holds more than carried overlap
        chunk_section = section
        index = 0

        def flush(carry=None):
            nonlocal parts, has_new, index, chunk_section
            if not has_new:
                return
            body = "\n\n".join(p[0] for p in parts)
            header = f"{title} ({doc_id}), page {page}"
            if chunk_section and not body.startswith(chunk_section):
                header += f"\nSection: {chunk_section}"
            chunks.append({
                "chunk_id": f"{doc_id}-p{page}-c{index}",
                "doc_id": doc_id,
                "doc_title": title,
                "page": page,
                "chunk_index": index,
                "section": chunk_section,
                "content": body,
                "text": f"{header}\n\n{body}",
                "has_table": any(p[1] for p in parts),
                "char_count": len(body),
            })
            index += 1
            parts = [(carry, False)] if carry else []
            has_new = False
            chunk_section = section

        for e in [x for x in elements if x["page"] == page]:
            is_table = e["type"] == "table"
            pieces = [e["text"]] if is_table or len(e["text"]) <= max_chars else _cut(e["text"], max_chars, overlap)
            for piece in pieces:
                size = sum(len(p[0]) + 2 for p in parts)
                if has_new and size + len(piece) > max_chars:
                    last_text = next((p[0] for p in reversed(parts) if not p[1]), None)
                    flush(carry=_tail(last_text, overlap) if last_text and not is_table else None)
                if e["type"] in HEADING_TYPES:
                    section = piece
                    if not parts:
                        chunk_section = section
                parts.append((piece, is_table))
                has_new = True
        flush()
    return chunks


def normalize(text: str) -> str:
    """Lower case, keep letters, digits, & and -, single spaces, padded: ' lm-sn-06 puffwick butter popcorn '."""
    return " " + " ".join(re.sub(r"[^a-z0-9&-]+", " ", text.lower()).split()) + " "


def alias_index(synonyms: list) -> list:
    """[(normalized alias, entity_type, entity_id)] usable for tagging, from ont_synonyms rows
    (dicts with alias_norm, entity_type, entity_id, sources)."""
    index = set()
    for s in synonyms:
        if s["entity_type"] not in TAG_TYPES:
            continue
        sources = set(s["sources"].split(", "))
        if s["entity_type"] in {"FiscalQuarter", "FiscalYear"} and sources <= RELATIVE_SOURCES:
            continue
        if sources <= QUESTION_ONLY_SOURCES:
            continue
        alias = normalize(s["alias_norm"])
        if len(alias.strip()) >= 2:
            index.add((alias, s["entity_type"], s["entity_id"]))
    return sorted(index)


def tag(text: str, index: list, product_category: dict) -> dict:
    """Entities mentioned in `text`: entity_ids ('Type:id'), skus and categories (named, or of a named product)."""
    padded = normalize(text)
    found = {(t, i) for alias, t, i in index if alias in padded}
    skus = sorted(i for t, i in found if t == "Product")
    categories = sorted({i for t, i in found if t == "Category"} | {product_category[s] for s in skus if s in product_category})
    return {
        "entity_ids": sorted(f"{t}:{i}" for t, i in found),
        "skus": skus,
        "categories": categories,
    }


def checks(chunks: list, documents: list, rule_pages: list, skus: list, max_chars: int = MAX_CHARS) -> list:
    """Plan task 2.4 "done when" checks: [(check_id, description, expected, actual)].

    documents: [{'doc_id', 'pages', 'scanned'}]; rule_pages: [(rule_id, doc_id, 'page or a-b')]; skus: all product SKUs.
    """
    pages = {d["doc_id"]: d["pages"] for d in documents}
    with_chunks = {c["doc_id"] for c in chunks if c["char_count"] > 0}
    chunk_pages = {(c["doc_id"], c["page"]) for c in chunks}
    scanned = [d["doc_id"] for d in documents if d["scanned"]]

    def missing_pages(doc_id, page):
        first, last = (int(p) for p in (str(page).split("-") + [str(page)])[:2])
        return any((doc_id, p) not in chunk_pages for p in range(first, last + 1))

    catalog_skus = {s for c in chunks if c["doc_id"] == "DOC-07" for s in c["skus"]}
    return [
        ("C1", "every library document has at least one chunk", len(documents), len([d for d in pages if d in with_chunks])),
        ("C2", "scanned documents (OCR) with non-empty chunks", len(scanned), len([d for d in scanned if d in with_chunks])),
        ("C3", "chunks on a page the document does not have (expected 0)", 0,
         len([c for c in chunks if not 1 <= c["page"] <= pages.get(c["doc_id"], 0)])),
        ("C4", "rule pointers whose document page has no chunk (expected 0)", 0,
         len([r for r in rule_pages if missing_pages(r[1], r[2])])),
        ("C5", "product SKUs tagged in the product specification catalog (DOC-07)", len(set(skus)), len(catalog_skus & set(skus))),
        ("C6", "unique chunk ids", len(chunks), len({c["chunk_id"] for c in chunks})),
        ("C7", "non-table chunks longer than the limit (expected 0)", 0,
         len([c for c in chunks if c["char_count"] > max_chars and not c["has_table"]])),
    ]
