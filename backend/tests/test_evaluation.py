"""Evaluation dataset validation, loader and service tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from app.evaluation.datasets.loader import load_evaluation_dataset
from app.evaluation.datasets.models import EvaluationDataset, EvaluationQuery
from app.evaluation.evaluation_service import EVALUATION_MODES, EvaluationService
from app.utils.errors import EvaluationError
from tests.helpers import InMemoryVectorStore, build_container, make_settings


@pytest.fixture
def eval_case(case_root: Path):
    settings = make_settings(case_root)
    store = InMemoryVectorStore()
    container = build_container(settings, vector_store=store)
    yield settings, container, store
    container.close()


def _ingest_corpus(container, store: InMemoryVectorStore) -> dict[str, str]:
    texts = {
        "pandas": b"Pandas bamboo pandas bamboo bamboo pandas eat bamboo.",
        "budget": b"Quarterly budget review covers revenue, expenses and forecast planning.",
        "deploy": b"Deployment rollback script verifies the health endpoint after release.",
    }
    ids: dict[str, str] = {}
    for name, data in texts.items():
        metadata = {"category": "ops"} if name == "deploy" else None
        result = container.ingestion_pipeline.ingest(data, f"{name}.txt", metadata)
        chunk_ids = [
            chunk_id
            for chunk_id, record in store.records.items()
            if record.metadata.get("document_id") == result.document.document_id
        ]
        assert len(chunk_ids) == 1
        ids[name] = chunk_ids[0]
    return ids


def _dataset(chunk_ids: dict[str, str]) -> EvaluationDataset:
    return EvaluationDataset.model_validate(
        {
            "name": "unit-eval",
            "description": "Small labelled corpus",
            "version": "1",
            "queries": [
                {
                    "query_id": "q-pandas",
                    "query": "pandas bamboo",
                    "relevant_chunk_ids": [chunk_ids["pandas"]],
                },
                {
                    "query_id": "q-deploy",
                    "query": "deployment rollback",
                    "relevant": {chunk_ids["deploy"]: 2},
                    "filters": {"category": "ops"},
                },
            ],
        }
    )


def test_query_relevance_map_and_validation() -> None:
    query = EvaluationQuery.model_validate(
        {
            "query_id": " q1 ",
            "query": "  what is x  ",
            "relevant_chunk_ids": ["a", "a", " b "],
            "relevant": {"b": 2, "c": 1.5},
            "filters": {"category": ["hr", "ops"], "score": {"$gte": 1}},
        }
    )
    assert query.query_id == "q1"
    assert query.query == "what is x"
    assert query.relevant_chunk_ids == ["a", "b"]
    assert query.relevance_map == {"a": 1.0, "b": 2.0, "c": 1.5}
    assert query.filters == {"category": ["hr", "ops"], "score": {"$gte": 1}}

    invalid_payloads: list[dict[str, Any]] = [
        {"query": "   ", "relevant_chunk_ids": ["a"]},
        {"query": "", "relevant_chunk_ids": ["a"]},
        {"query_id": "   ", "query": "x", "relevant_chunk_ids": ["a"]},
        {"query": "x"},
        {"query": "x", "relevant_chunk_ids": []},
        {"query": "x", "relevant_chunk_ids": ["  "]},
        {"query": "x", "relevant": {}},
        {"query": "x", "relevant": {"a": -1}},
        {"query": "x", "relevant": {"a": 0}},
        {"query": "x", "relevant": {"a": float("nan")}},
        {"query": "x", "relevant": {"a": float("inf")}},
        {"query": "x", "relevant": {"a": "not-a-number"}},
        {"query": "x", "relevant": {"  ": 1}},
        {"query": "x", "relevant_chunk_ids": ["a"], "filters": {"bad key": "x"}},
        {"query": "x", "relevant_chunk_ids": ["a"], "filters": {"a": []}},
        {"query": "x", "relevant_chunk_ids": ["a"], "unexpected": True},
    ]
    for payload in invalid_payloads:
        with pytest.raises(ValidationError):
            EvaluationQuery.model_validate(payload)


def test_dataset_validation() -> None:
    valid = {
        "name": " demo ",
        "queries": [
            {"query": "one", "relevant_chunk_ids": ["a"]},
            {"query": "two", "relevant": {"b": 3}},
        ],
    }
    dataset = EvaluationDataset.model_validate(valid)
    assert dataset.name == "demo"
    assert len(dataset.queries) == 2
    assert dataset.description is None
    assert dataset.version is None

    invalid_payloads: list[dict[str, Any]] = [
        {"name": "   ", "queries": [{"query": "one", "relevant_chunk_ids": ["a"]}]},
        {"name": "x", "queries": []},
        {"name": "x"},
        {"name": "x", "queries": [{"query": "one", "relevant_chunk_ids": ["a"]}], "extra": 1},
        {
            "name": "x",
            "queries": [
                {"query_id": "dup", "query": "one", "relevant_chunk_ids": ["a"]},
                {"query_id": "dup", "query": "two", "relevant_chunk_ids": ["b"]},
            ],
        },
        {
            "name": "x",
            "queries": [
                {"query_id": "q1", "query": "one", "relevant_chunk_ids": ["a"]},
                {"query_id": " q1 ", "query": "two", "relevant_chunk_ids": ["b"]},
            ],
        },
    ]
    for payload in invalid_payloads:
        with pytest.raises(ValidationError):
            EvaluationDataset.model_validate(payload)


def test_dataset_loader_errors_and_success(case_root: Path) -> None:
    path = case_root / "dataset.json"
    with pytest.raises(EvaluationError) as missing:
        load_evaluation_dataset(path)
    assert missing.value.code == "evaluation_failed"
    assert missing.value.status_code == 400
    assert "not found" in missing.value.message

    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(EvaluationError) as malformed:
        load_evaluation_dataset(path)
    assert "could not be read" in malformed.value.message
    assert "JSONDecodeError" in malformed.value.message

    path.write_text(json.dumps({"name": "x", "queries": []}), encoding="utf-8")
    with pytest.raises(EvaluationError) as invalid:
        load_evaluation_dataset(path)
    assert "dataset is invalid" in invalid.value.message
    assert "queries" in invalid.value.message

    path.write_text(json.dumps(["not", "an", "object"]), encoding="utf-8")
    with pytest.raises(EvaluationError):
        load_evaluation_dataset(path)

    path.write_text(
        json.dumps(
            {
                "name": "loaded",
                "queries": [{"query": "pandas", "relevant_chunk_ids": ["fc01a42c-8b97-4c5c-ae0e-0e2a5bb0c3a1"]}],
            }
        ),
        encoding="utf-8",
    )
    loaded = load_evaluation_dataset(path)
    assert loaded.name == "loaded"
    assert len(loaded.queries) == 1


def test_evaluation_service_all_modes_and_metrics(eval_case) -> None:
    settings, container, store = eval_case
    chunk_ids = _ingest_corpus(container, store)
    dataset = _dataset(chunk_ids)
    service: EvaluationService = container.evaluation_service

    report = service.evaluate(
        dataset,
        k_values=[2, 1, 2],
        modes=["semantic", "bm25", "hybrid", "hybrid_reranked"],
    )

    assert report.dataset_name == "unit-eval"
    assert report.k_values == [1, 2]
    assert list(report.modes) == ["semantic", "bm25", "hybrid", "hybrid_reranked"]
    assert report.generated_at.endswith("+00:00") or report.generated_at
    assert report.settings["evaluation_top_k"] == settings.evaluation_top_k
    assert report.settings["rrf_k"] == settings.rrf_k
    assert report.settings["retrieval_score_threshold"] == settings.retrieval_score_threshold
    assert report.settings["reranker_model"] == settings.reranker_model

    for mode_name in ("semantic", "bm25", "hybrid", "hybrid_reranked"):
        mode = report.modes[mode_name]
        assert mode.mode == mode_name
        assert mode.query_count == 2
        assert set(mode.metrics) == {"1", "2"}
        assert mode.reranked is (mode_name == "hybrid_reranked")
        assert [query.query_id for query in mode.queries] == ["q-pandas", "q-deploy"]
        for k_key in ("1", "2"):
            for metric in ("mrr", "precision", "recall", "ndcg"):
                value = mode.metrics[k_key][metric]
                assert 0.0 <= value <= 1.0
                expected = sum(q.metrics[k_key][metric] for q in mode.queries) / len(mode.queries)
                assert value == pytest.approx(round(expected, 6), abs=1e-6)

    pandas_semantic = report.modes["semantic"].queries[0]
    assert pandas_semantic.query_id == "q-pandas"
    assert pandas_semantic.relevant_count == 1
    assert pandas_semantic.relevance == {chunk_ids["pandas"]: 1.0}
    assert len(pandas_semantic.retrieved_ids) <= 2
    assert pandas_semantic.retrieved_ids[0] == chunk_ids["pandas"]
    assert pandas_semantic.metrics["1"]["mrr"] == pytest.approx(1.0)
    assert pandas_semantic.metrics["1"]["precision"] == pytest.approx(1.0)
    assert pandas_semantic.metrics["1"]["recall"] == pytest.approx(1.0)
    assert pandas_semantic.metrics["1"]["ndcg"] == pytest.approx(1.0)
    assert pandas_semantic.reranked is False
    assert "total_ms" in pandas_semantic.timings_ms

    reranked_query = report.modes["hybrid_reranked"].queries[0]
    assert reranked_query.reranked is True
    assert reranked_query.retrieved_ids[0] == chunk_ids["pandas"]
    assert reranked_query.metrics["1"]["mrr"] == pytest.approx(1.0)
    assert "rerank_ms" in reranked_query.timings_ms

    # Graded relevance: NDCG uses the grade supplied in the dataset.
    deploy_query = report.modes["hybrid"].queries[1]
    assert deploy_query.relevant_count == 1
    assert deploy_query.relevance == {chunk_ids["deploy"]: 2.0}
    assert deploy_query.retrieved_ids[0] == chunk_ids["deploy"]
    assert deploy_query.metrics["1"]["ndcg"] == pytest.approx(1.0)


def test_evaluation_service_filters_are_forwarded(eval_case) -> None:
    _, container, store = eval_case
    chunk_ids = _ingest_corpus(container, store)
    dataset = EvaluationDataset.model_validate(
        {
            "name": "filtered",
            "queries": [
                {
                    "query": "pandas bamboo",
                    "relevant_chunk_ids": [chunk_ids["pandas"]],
                    "filters": {"category": "does-not-exist"},
                }
            ],
        }
    )
    report = container.evaluation_service.evaluate(
        dataset, k_values=[1], modes=["semantic", "bm25", "hybrid"]
    )
    for mode in report.modes.values():
        query = mode.queries[0]
        assert query.retrieved_ids == []
        assert query.metrics["1"]["mrr"] == 0.0
        assert query.metrics["1"]["precision"] == 0.0
        assert query.metrics["1"]["recall"] == 0.0
        assert query.metrics["1"]["ndcg"] == 0.0
        assert mode.metrics["1"]["mrr"] == 0.0


def test_evaluation_service_defaults_and_normalization(eval_case) -> None:
    settings, container, store = eval_case
    chunk_ids = _ingest_corpus(container, store)
    dataset = _dataset(chunk_ids)

    default_report = container.evaluation_service.evaluate(dataset)
    assert default_report.k_values == [settings.evaluation_top_k]
    assert list(default_report.modes) == list(EVALUATION_MODES)
    for mode in default_report.modes.values():
        assert mode.query_count == 2

    normalized = container.evaluation_service.evaluate(
        dataset,
        k_values=[3, 1, 3],
        modes=[" HYBRID ", "hybrid", "BM25"],
    )
    assert normalized.k_values == [1, 3]
    assert list(normalized.modes) == ["hybrid", "bm25"]
    for mode in normalized.modes.values():
        for query in mode.queries:
            assert len(query.retrieved_ids) <= 3
            assert set(query.metrics) == {"1", "3"}


def test_evaluation_service_rejects_invalid_arguments(eval_case) -> None:
    _, container, store = eval_case
    chunk_ids = _ingest_corpus(container, store)
    dataset = _dataset(chunk_ids)
    service = container.evaluation_service

    for k_values in ([0], [-1], [201], [True], ["x"], list(range(1, 12))):
        with pytest.raises(EvaluationError) as exc_info:
            service.evaluate(dataset, k_values=k_values)  # type: ignore[arg-type]
        assert exc_info.value.code == "evaluation_failed"

    for modes in (["unknown"], [], ["semantic", "nope"]):
        with pytest.raises(EvaluationError):
            service.evaluate(dataset, modes=modes)

    empty = EvaluationDataset.model_construct(name="empty", queries=[])
    with pytest.raises(EvaluationError) as empty_exc:
        service.evaluate(empty)
    assert "no queries" in empty_exc.value.message
