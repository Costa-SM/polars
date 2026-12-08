from __future__ import annotations

import time

import pytest

import polars as pl
from polars.testing import assert_frame_equal


def _stage(lf: pl.LazyFrame) -> pl.LazyFrame:
    return lf.join(lf.select("idx", y=pl.col("x") + 1), on="idx", how="left").select(
        "idx", x=pl.col("x") + pl.col("y")
    )


def test_optimize_plan_matches_unoptimized_result() -> None:
    lf = pl.LazyFrame({"idx": [0, 1, 2], "x": [1, 2, 3]})
    expected = lf
    actual = lf
    for _ in range(6):
        expected = _stage(expected)
        actual = _stage(actual).optimize_plan()

    assert actual.collect_schema() == expected.collect_schema()
    assert_frame_equal(actual.collect(), expected.collect(), check_row_order=False)


def test_optimize_plan_resolves_deep_diamond_quickly() -> None:
    lf = pl.LazyFrame({"idx": [0, 1, 2], "x": [1, 2, 3]})
    for _ in range(24):
        lf = _stage(lf).optimize_plan()

    start = time.perf_counter()
    schema = lf.collect_schema()
    assert time.perf_counter() - start < 5
    assert schema == pl.Schema({"idx": pl.Int64, "x": pl.Int64})


def test_optimize_plan_cache_horizontal_concat() -> None:
    frame = pl.LazyFrame({"idx": [0, 1, 2], "x": [1, 2, 3]}).cache()
    for _ in range(22):
        frame = pl.concat(
            [frame.select("idx"), frame.select(pl.col("x") + 1)], how="horizontal"
        ).cache()

    start = time.perf_counter()
    assert frame.collect_schema().names() == ["idx", "x"]
    assert time.perf_counter() - start < 5


def test_optimize_plan_raises_resolve_errors_early() -> None:
    lf = pl.LazyFrame({"a": [1]}).select("b")
    with pytest.raises(pl.exceptions.ColumnNotFoundError):
        lf.optimize_plan()


def test_optimize_plan_serialize_roundtrip() -> None:
    lf = pl.LazyFrame({"a": [1, 2, 3]}).select(b=pl.col("a") + 1).optimize_plan()
    result = pl.LazyFrame.deserialize(lf.serialize())
    assert_frame_equal(result.collect(), lf.collect())


def test_optimize_plan_explain() -> None:
    lf = pl.LazyFrame({"a": [1, 2, 3]}).select(b=pl.col("a") + 1).optimize_plan()
    assert "b" in lf.explain()
    assert "b" in lf.explain(optimized=False)
