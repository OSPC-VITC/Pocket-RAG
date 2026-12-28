# Evaluation Datasets

`POST /api/v1/evaluate` measures retrieval quality against labelled queries. Labels must
reference real `chunk_id` values from your indexed corpus (for example ids returned by
`POST /api/v1/retrieve` or stored in the vector/BM25 indexes).

**No default dataset file is shipped.** `evaluation/datasets/evaluation_dataset.json`
is intentionally absent so no fabricated relevance labels produce misleading metrics.
Without an inline `dataset` in the request, the endpoint loads
`EVALUATION_DATASET_PATH` (default: this directory's `evaluation_dataset.json`) and
returns `400 evaluation_failed` if the file does not exist or is invalid.

## File format

```json
{
  "name": "employee-handbook",
  "description": "Optional description",
  "version": "1.0",
  "queries": [
    {
      "query_id": "q1",
      "query": "How many days of annual leave do employees get?",
      "relevant_chunk_ids": ["chunk-id-1", "chunk-id-2"]
    },
    {
      "query_id": "q2",
      "query": "How are travel expenses reimbursed?",
      "relevant": {"chunk-id-3": 2.0, "chunk-id-4": 1.0},
      "filters": {"category": "finance"}
    }
  ]
}
```

## Schema rules

- `queries` is required and must be non-empty. Duplicate non-null `query_id` values are
  rejected.
- Each query requires `query` (non-blank after trimming) and **at least one** of:
  - `relevant_chunk_ids`: non-empty list of unique non-blank chunk ids (each assigned
    relevance grade `1.0`), or
  - `relevant`: non-empty object mapping chunk id → finite non-negative numeric grade,
    with at least one grade greater than zero. Grades override any `relevant_chunk_ids`
    value for the same id.
- Optional per-query `filters` use the same validated metadata filter format as
  `/retrieve` / `/chat` (see `API.md`).
- Unknown fields are rejected (`extra="forbid"`).
- Query ids are optional but recommended for readable per-query reports.

## Usage

Inline request:

```bash
curl -X POST http://localhost:8000/api/v1/evaluate \
  -H "Content-Type: application/json" \
  -d '{
    "dataset": {
      "name": "smoke",
      "queries": [
        {"query": "annual leave days", "relevant_chunk_ids": ["chunk-id-1"]}
      ]
    },
    "k_values": [1, 3, 5],
    "modes": ["semantic", "bm25", "hybrid", "hybrid_reranked"]
  }'
```

File-based: create this directory's `evaluation_dataset.json` using the format above and
call `POST /api/v1/evaluate` with `{}` (or only `k_values`/`modes`).

## Metrics

For each query, mode and k:

- **MRR@k** — `1 / rank` of the first relevant chunk in top k, `0` if none.
- **Precision@k** — unique relevant chunks in top k divided by `k`.
- **Recall@k** — unique relevant chunks in top k divided by total relevant chunks.
- **NDCG@k** — `(2^grade - 1) / log2(rank + 1)` summed over top k, divided by the ideal
  DCG@k over the query's grades sorted descending (binary grade `1.0` for
  `relevant_chunk_ids`).

Mode metrics are averaged across all queries. Mode names: `semantic`, `bm25`, `hybrid`
(RRF fusion), `hybrid_reranked` (hybrid + CrossEncoder reranking).
