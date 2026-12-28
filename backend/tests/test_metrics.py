"""Retrieval metric tests with hand-computed expected values."""

from __future__ import annotations

import math

import pytest

from app.evaluation.metrics import ndcg_at_k, precision_at_k, recall_at_k, reciprocal_rank


def test_reciprocal_rank() -> None:
    assert reciprocal_rank(["b"], ["x", "b", "c"]) == 0.5
    assert reciprocal_rank(["a"], ["a", "b"]) == 1.0
    assert reciprocal_rank(["z"], ["a", "b"]) == 0.0
    assert reciprocal_rank(["b"], ["x", "b"], k=1) == 0.0
    assert reciprocal_rank(["b"], ["x", "b"], k=2) == 0.5
    assert reciprocal_rank(["a"], ["x", "a", "a"]) == 0.5
    assert reciprocal_rank(["a"], ["a", "a"]) == 1.0
    with pytest.raises(ValueError):
        reciprocal_rank(["a"], ["a"], k=0)


def test_precision_at_k() -> None:
    relevant = ["a", "c", "z"]
    retrieved = ["a", "b", "c", "c", "d"]
    assert precision_at_k(relevant, retrieved, 1) == 1.0
    assert precision_at_k(relevant, retrieved, 2) == 0.5
    assert precision_at_k(relevant, retrieved, 3) == pytest.approx(2 / 3)
    # Duplicate c is not counted twice at k=4.
    assert precision_at_k(relevant, retrieved, 4) == 0.5
    assert precision_at_k(relevant, [], 5) == 0.0
    with pytest.raises(ValueError):
        precision_at_k(relevant, retrieved, 0)


def test_recall_at_k() -> None:
    relevant = ["a", "c", "z"]
    retrieved = ["a", "b", "c"]
    assert recall_at_k(relevant, retrieved, 1) == pytest.approx(1 / 3)
    assert recall_at_k(relevant, retrieved, 2) == pytest.approx(1 / 3)
    assert recall_at_k(relevant, retrieved, 3) == pytest.approx(2 / 3)
    assert recall_at_k(relevant, ["a", "c", "z"], 3) == 1.0
    assert recall_at_k([], retrieved, 3) == 0.0
    with pytest.raises(ValueError):
        recall_at_k(relevant, retrieved, -1)


def test_ndcg_graded_and_binary() -> None:
    relevance = {"a": 3.0, "b": 1.0, "c": 2.0}
    retrieved = ["a", "x", "b"]
    dcg = (2**3 - 1) / math.log2(2) + (2**1 - 1) / math.log2(4)
    idcg = (
        (2**3 - 1) / math.log2(2)
        + (2**2 - 1) / math.log2(3)
        + (2**1 - 1) / math.log2(4)
    )
    assert ndcg_at_k(relevance, retrieved, 3) == pytest.approx(dcg / idcg)
    assert ndcg_at_k(relevance, retrieved, 1) == 1.0
    assert ndcg_at_k(relevance, ["x", "y"], 2) == 0.0
    # Sequence form uses binary grades.
    assert ndcg_at_k(["a", "b"], ["b", "a"], 2) == pytest.approx(1.0)
    assert ndcg_at_k(["a", "b"], ["a", "x"], 2) == pytest.approx(1.0 / (1 + 1 / math.log2(3)))
    assert ndcg_at_k(["a"], ["a", "a"], 2) == 1.0
    assert ndcg_at_k([], ["a"], 2) == 0.0

    with pytest.raises(ValueError):
        ndcg_at_k(relevance, retrieved, 0)
    with pytest.raises(ValueError):
        ndcg_at_k({"a": -1.0}, retrieved, 1)
