-- Task 2.3: parse the 10 PDFs with ai_parse_document (PRD FR-3, SAD section 3.2), including the scanned doc 08 (OCR).
--
-- A STREAMING table, so each PDF is parsed once. CI re-uploads the files on every deploy; Auto Loader ignores
-- files it has already processed (cloudFiles.allowOverwrites is false by default), so a re-upload costs nothing.
-- If a PDF's content changes under the same name, run a full refresh of docs_parsed (or give the file a new name).
-- The PDF bytes are not stored: only the parser output (VARIANT) and counts for checks.

CREATE OR REFRESH STREAMING TABLE docs_parsed (
  doc_id STRING COMMENT 'Document code from the file name, e.g. DOC-02 for 02-trade-promotion-policy.pdf.',
  file_name STRING COMMENT 'PDF file name, e.g. 02-trade-promotion-policy.pdf.',
  file_path STRING COMMENT 'Full path of the PDF in the raw volume.',
  file_size BIGINT COMMENT 'PDF size in bytes.',
  file_modified TIMESTAMP COMMENT 'Modification time of the file when it was parsed.',
  parsed VARIANT COMMENT 'ai_parse_document output (version 2.0): document.pages, document.elements (type, content, bbox with page_id from 0), error_status, metadata.',
  error_status STRING COMMENT 'Parser error, NULL when parsing succeeded.',
  page_count INT COMMENT 'Pages the parser found.',
  element_count INT COMMENT 'Layout elements the parser found (headers, text, tables, ...).',
  text_chars INT COMMENT 'Characters of text across all elements. Above 0 for the scanned doc 08 means OCR worked.',
  parser_version STRING COMMENT 'ai_parse_document output version.',
  parsed_at TIMESTAMP COMMENT 'When the document was parsed.',
  CONSTRAINT parsed_without_error EXPECT (error_status IS NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT has_pages EXPECT (page_count >= 1) ON VIOLATION FAIL UPDATE,
  CONSTRAINT has_text EXPECT (text_chars > 0) ON VIOLATION FAIL UPDATE
)
COMMENT 'Documents: one row per PDF in the library, parsed by ai_parse_document (OCR for scanned pages). Input to docs_chunks (task 2.4).'
AS WITH files AS (
  SELECT
    regexp_extract(path, '([^/]+)$', 1) AS file_name,
    path, length, modificationTime,
    ai_parse_document(content, map('version', '2.0')) AS parsed
  FROM STREAM read_files('${source_volume_path}/pdfs', format => 'binaryFile', pathGlobFilter => '*.pdf')
)
SELECT
  concat('DOC-', substr(file_name, 1, 2)) AS doc_id,
  file_name,
  path AS file_path,
  length AS file_size,
  modificationTime AS file_modified,
  parsed,
  CAST(parsed:error_status AS STRING) AS error_status,
  size(CAST(parsed:document:pages AS ARRAY<VARIANT>)) AS page_count,
  size(CAST(parsed:document:elements AS ARRAY<VARIANT>)) AS element_count,
  aggregate(
    transform(CAST(parsed:document:elements AS ARRAY<VARIANT>), e -> coalesce(length(CAST(e:content AS STRING)), 0)),
    0, (acc, n) -> acc + n
  ) AS text_chars,
  CAST(parsed:metadata:version AS STRING) AS parser_version,
  current_timestamp() AS parsed_at
FROM files;

-- Checks (plan task 2.3 "done when"): 10 rows, every library document parsed, page counts match the PDFs, doc 08 has
-- OCR text. Expected values come from ont_documents (larkmoor.yaml, whose page counts a test checks against the PDFs).
CREATE OR REFRESH MATERIALIZED VIEW dq_docs_checks (
  CONSTRAINT check_passes EXPECT (actual = expected) ON VIOLATION FAIL UPDATE
)
COMMENT 'Data quality: every library document is parsed once, without error, with the right page count; the scanned doc 08 has text.'
AS
SELECT 'P1' AS check_id, 'parsed documents = library documents' AS description,
  (SELECT count(*) FROM ont_documents) AS expected,
  (SELECT count(*) FROM docs_parsed) AS actual
UNION ALL SELECT 'P2', 'every library document is parsed exactly once',
  (SELECT count(*) FROM ont_documents),
  (SELECT count(*) FROM ont_documents d WHERE (SELECT count(*) FROM docs_parsed p WHERE p.file_name = d.file_name) = 1)
UNION ALL SELECT 'P3', 'page count from the parser = page count of the PDF',
  (SELECT count(*) FROM ont_documents),
  (SELECT count(*) FROM ont_documents d JOIN docs_parsed p ON p.file_name = d.file_name AND p.page_count = d.pages)
UNION ALL SELECT 'P4', 'doc_id from the file name = doc_id in the ontology',
  (SELECT count(*) FROM ont_documents),
  (SELECT count(*) FROM ont_documents d JOIN docs_parsed p ON p.file_name = d.file_name AND p.doc_id = d.doc_id)
UNION ALL SELECT 'P5', 'scanned documents with OCR text',
  (SELECT count(*) FROM ont_documents WHERE scanned),
  (SELECT count(*) FROM ont_documents d JOIN docs_parsed p ON p.file_name = d.file_name WHERE d.scanned AND p.text_chars > 0);
