"""Task 2.4 job: build docs_chunks (Delta, Change Data Feed on) from docs_parsed, then check it.

Why a job and not the pipeline: the AI Search index (task 2.5) syncs from a Delta table's change feed. Pipeline
materialized views expose a change feed only with extra metadata, and chunk tags must follow ontology changes,
which a streaming table would not pick up. So this job MERGEs into a plain Delta table: unchanged chunks are
left alone, so the index only re-embeds what changed.

Usage (job parameters): build_chunks.py <src/docs dir> <catalog.schema>
"""

import json
import sys


def main(src_dir: str, schema: str) -> None:
    sys.path.insert(0, src_dir)
    import chunking
    from pyspark.sql import SparkSession

    spark = SparkSession.builder.getOrCreate()

    def rows(query: str) -> list:
        return [r.asDict() for r in spark.sql(query).collect()]

    documents = rows(f"SELECT doc_id, title, pages, scanned FROM {schema}.ont_documents")
    parsed = rows(f"SELECT doc_id, to_json(parsed) AS parsed FROM {schema}.docs_parsed")
    synonyms = rows(f"SELECT alias_norm, entity_type, entity_id, sources FROM {schema}.ont_synonyms")
    products = {r["sku"]: r["category"] for r in rows(f"SELECT sku, category FROM {schema}.gold_products")}
    rule_pages = [(r["rule_id"], r["document_id"], r["page"]) for r in rows(f"SELECT rule_id, document_id, page FROM {schema}.ont_rule_references")]

    titles = {d["doc_id"]: d["title"] for d in documents}
    index = chunking.alias_index(synonyms)
    chunks = []
    for doc in sorted(parsed, key=lambda d: d["doc_id"]):
        elements = chunking.elements_from_parsed(json.loads(doc["parsed"]))
        for chunk in chunking.chunk_document(doc["doc_id"], titles.get(doc["doc_id"], doc["doc_id"]), elements):
            chunk.update(chunking.tag(chunk["text"], index, products))
            chunk["entity_ids_text"] = " ".join(chunk["entity_ids"])
            chunk["token_estimate"] = (len(chunk["text"]) + 3) // 4
            chunks.append(chunk)
    print(f"{len(chunks)} chunks from {len(parsed)} documents; {len(index)} aliases used for tagging")

    spark.sql(f"""
      CREATE TABLE IF NOT EXISTS {schema}.docs_chunks (
        chunk_id STRING NOT NULL COMMENT 'Chunk key, e.g. DOC-02-p2-c0 (document, page, chunk on the page).',
        doc_id STRING COMMENT 'Document code, e.g. DOC-02.',
        doc_title STRING COMMENT 'Document title. Cite as: <doc_title> (<doc_id>), p. <page>.',
        page INT COMMENT 'Page of the PDF the chunk comes from (from 1). A chunk never crosses a page.',
        chunk_index INT COMMENT 'Position of the chunk on its page, from 0.',
        section STRING COMMENT 'Last section heading before the chunk, if any.',
        content STRING COMMENT 'The chunk text without its header.',
        text STRING COMMENT 'Header (title, doc_id, page, section) + content. This is what is embedded and returned.',
        has_table BOOLEAN COMMENT 'True when the chunk contains a table (kept whole, as cell | cell rows).',
        char_count INT COMMENT 'Characters in content.',
        token_estimate INT COMMENT 'Approximate tokens in text (characters / 4).',
        entity_ids ARRAY<STRING> COMMENT 'Ontology entities mentioned, as Type:id, e.g. Product:LM-SN-06, Distributor:D01.',
        skus ARRAY<STRING> COMMENT 'Product SKUs mentioned, e.g. LM-SN-06.',
        categories ARRAY<STRING> COMMENT 'Categories mentioned, or of the products mentioned.',
        entity_ids_text STRING COMMENT 'entity_ids joined by spaces, for simple text filters.',
        updated_at TIMESTAMP COMMENT 'When this chunk last changed.'
      )
      COMMENT 'Documents: page-aware chunks of the 10 PDFs, tagged with ontology entities. Source of the AI Search index (Delta Sync, change data feed).'
      TBLPROPERTIES (delta.enableChangeDataFeed = true)
    """)

    columns = ["chunk_id", "doc_id", "doc_title", "page", "chunk_index", "section", "content", "text", "has_table",
               "char_count", "token_estimate", "entity_ids", "skus", "categories", "entity_ids_text"]
    schema_ddl = ("chunk_id STRING, doc_id STRING, doc_title STRING, page INT, chunk_index INT, section STRING, "
                  "content STRING, text STRING, has_table BOOLEAN, char_count INT, token_estimate INT, "
                  "entity_ids ARRAY<STRING>, skus ARRAY<STRING>, categories ARRAY<STRING>, entity_ids_text STRING")
    spark.createDataFrame([tuple(c[k] for k in columns) for c in chunks], schema_ddl).createOrReplaceTempView("new_chunks")
    changed = " OR ".join(f"NOT (t.{k} <=> s.{k})" for k in columns[1:])
    spark.sql(f"""
      MERGE INTO {schema}.docs_chunks t USING new_chunks s ON t.chunk_id = s.chunk_id
      WHEN MATCHED AND ({changed}) THEN UPDATE SET {", ".join(f"t.{k} = s.{k}" for k in columns[1:])}, t.updated_at = current_timestamp()
      WHEN NOT MATCHED THEN INSERT ({", ".join(columns)}, updated_at) VALUES ({", ".join(f"s.{k}" for k in columns)}, current_timestamp())
      WHEN NOT MATCHED BY SOURCE THEN DELETE
    """)
    print("merged into", f"{schema}.docs_chunks")

    stored = rows(f"SELECT chunk_id, doc_id, page, char_count, has_table, skus FROM {schema}.docs_chunks")
    results = chunking.checks(stored, documents, rule_pages, list(products))
    spark.createDataFrame(
        [(cid, desc, int(exp), int(act), int(exp) == int(act)) for cid, desc, exp, act in results],
        "check_id STRING, description STRING, expected BIGINT, actual BIGINT, passed BOOLEAN",
    ).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{schema}.dq_chunks_checks")
    for cid, desc, exp, act in results:
        print(f"{cid} {'OK  ' if exp == act else 'FAIL'} {desc}: expected {exp}, actual {act}")
    failed = [cid for cid, _, exp, act in results if exp != act]
    if failed:
        raise SystemExit(f"docs_chunks checks failed: {failed}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
