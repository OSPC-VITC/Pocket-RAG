# TODO / Known Limitations

The backend is functional end-to-end for the default Chroma setup. The items below are
conscious current limits or future work, not hidden placeholders.

## Retrieval and indexing

- **No automatic data migration between vector stores.** Switching `VECTOR_STORE_PROVIDER`
  from `chroma` to `pgvector` (or vice versa) requires re-ingesting documents; the two
  stores are not synchronized.
- **BM25 JSON index is single-node.** Concurrent writers rely on atomic file replace and
  mtime reload; there is no multi-writer coordination or distributed BM25 service.
- **Chroma and SQLite are single-instance local storage.** For horizontal scaling use
  pgvector + a shared metadata database (metadata is currently SQLite only).
- **Changing embedding model/dimension** requires a fresh collection (or clearing local
  data) and re-ingestion; mismatches fail loudly instead of mixing vectors.
- **Ingestion reindex** reparses the stored original file; if content parsing behavior
  changed between versions, reindex reflects the new preprocessing/chunking settings.
- **No document update endpoint.** Use delete + ingest, or `/reindex` after changing
  chunking/preprocessing settings.
- **Reranker is fail-open only.** There is no strict-rerank mode that turns reranker
  errors into HTTP failures.
- **Filters** support scalar equality, lists and `$in/$ne/$gte/$lte/$gt/$lt` only; no
  full-text, nested-object or OR filter syntax.

## Generation

- **Groq is the only LLM provider wired into production configuration.** The
  `LLMProvider` interface is replaceable, but no other hosted/local provider adapter ships.
- **No streaming responses**; `/chat` returns a single JSON payload.
- **No conversation memory** by design; clients must send self-contained queries.
- **Estimated token budgeting** uses `ceil(chars / 4)`, not the model tokenizer.
- **No answer-quality evaluation harness** (e.g. RAGAS/faithfulness scoring); evaluation
  covers retrieval metrics only.
- **Output guard disabled** via `OUTPUT_GUARD_ENABLED=false` weakens citation/fallback
  enforcement; keep it enabled in production.

## Security and operations

- **No authentication/authorization** is implemented; put the service behind an
  authenticated gateway/API key layer before exposing document upload/chat publicly.
- **Rate limiting is in-memory and per-process**; it resets on restart and is not shared
  across workers/replicas.
- **Metrics are in-process only** with no Prometheus/OpenTelemetry exporter or `/metrics`
  endpoint; traces are lightweight internal spans logged/attached in responses.
- **`DEBUG`, `SECRET_KEY` (signing), `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`** are
  parsed/reserved but not used by current features.
- **Prompt-injection defenses are heuristic** and should be combined with model/provider
  safeguards and monitoring.
- **Upload validation is application-level**; no antivirus/ malware scanning or sandboxed
  parser process.
- **PDF parsing is text-based** (PyMuPDF text extraction); scanned/image-only PDFs without
  an OCR layer yield a parse error. No OCR pipeline yet.
- **XLS reading uses the `xlrd` engine** through pandas; pandas emits a deprecation
  warning about xlrd and may require revisiting in future pandas versions.
- **No container image, deployment manifest or hosted-service config** in this repository
  yet.

## Evaluation

- **No labelled dataset is shipped.** `evaluation/datasets/evaluation_dataset.json` is
  intentionally absent; provide inline labels or create the file using the documented
  format. Without labels, `POST /evaluate` returns `400 evaluation_failed`.
- **Evaluation reuses current retrieval settings** and the currently indexed corpus;
  metrics are only meaningful with chunk ids that actually exist in the index.
- **MRR/Precision/Recall/NDCG only**; no latency SLO assertions or statistical tests.

## Frontend integration

- The frontend landing page is not yet wired to these API endpoints.
