# ADR-0002: How the source data gets into Databricks

| | |
|---|---|
| Status | Accepted (2026-12-05, by the user) |
| Related | [PRD section 1a](../PRD.md), [ADR-0001](0001-cross-source-questions.md) |

## Context
The brief says to read the 5 CSVs and 10 PDFs from a shared read-only volume, `/Volumes/ai_native_workshop/shared/larkmoor_data`. The real workspace has no such volume: the catalog is `ai_workshop`, and its `shared` schema has no volumes. The data pack exists only in the local `data/` folder (8.8 MB, of which `sales.csv` is 7.9 MB). It is fictional and already committed in Git.

Constraints:
- Nothing is deployed by hand.
- Writes go only to my own schema.
- A new engineer must be able to deploy from the README alone.

## Options
1. **Git + CI upload.** Commit `data/` to the Git repo (GitHub, per ADR-0003). The bundle creates schema `as1063` and volume `raw`. After `bundle deploy`, CI copies `data/` into the volume, then runs the pipeline.
   - \+ Fully reproducible, with no manual step. A fresh deploy rebuilds everything.
   - \+ The data is versioned alongside the code.
   - − About 9 MB in Git, and a CI upload on every `main` deploy (a few seconds).
2. **One-time manual upload** from a laptop with `databricks fs cp`.
   - \+ Fastest to start.
   - − It's a hand step, which goes against "nothing deployed by hand". The README needs a manual step, and a fresh environment depends on someone repeating it.
3. **Bundle-synced workspace files**, read from `/Workspace/...`.
   - \+ No volume is needed.
   - − `read_files` and `ai_parse_document` on workspace files are less standard than on volumes, which is a risk for the scanned PDF. Bundle sync is meant for code, not data.

## Decision
**Option 1: Git + CI upload into `/Volumes/ai_workshop/as1063/raw/`.**

## Consequences
- The CI deploy job becomes: `bundle deploy` (creates the schema, volume, pipeline, jobs and apps) → upload `data/` to the volume → data contract check → `bundle run` the pipeline and the document ingest job.
- The source path is one bundle variable, `source_volume_path`. If organisers later provide a shared volume, only that variable changes.
- The deploy service principal needs `USE CATALOG` and `CREATE SCHEMA` on `ai_workshop`. Other participants' bundles already create schemas this way.
- The `raw` volume is input only. The apps never write to it, and they get no grant on it beyond what the pipeline needs.
- The data is fictional, so keeping it in Git has no confidentiality concern. Real client data would instead land in cloud storage through an external location (see SAD section 7).
