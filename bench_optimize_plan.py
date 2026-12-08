"""Plan-resolution time of a diamond self-join chain, with and without optimize_plan()."""

import sys
import time

import polars as pl

HAS_OPTIMIZE_PLAN = hasattr(pl.LazyFrame, "optimize_plan")


def stage(lf: pl.LazyFrame) -> pl.LazyFrame:
    # `lf` is referenced twice, so each stage doubles the number of DSL paths.
    return lf.join(lf.select("idx", y=pl.col("x") + 1), on="idx", how="left").select(
        "idx", x=pl.col("x") + pl.col("y")
    )


def build(depth: int, *, freeze: bool) -> pl.LazyFrame:
    lf = pl.LazyFrame({"idx": [0, 1, 2], "x": [1, 2, 3]})
    for _ in range(depth):
        lf = stage(lf)
        if freeze:
            lf = lf.optimize_plan()
    return lf


def time_resolve(depth: int, *, freeze: bool) -> float:
    t0 = time.perf_counter()
    build(depth, freeze=freeze).collect_schema()
    return time.perf_counter() - t0


if __name__ == "__main__":
    max_depth = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    budget = 10.0  # stop the baseline once a single depth exceeds this many seconds
    print(f"{'depth':>5} {'baseline [s]':>14} {'optimize_plan [s]':>18}")
    baseline_done = False
    for depth in range(2, max_depth + 1, 2):
        base = (
            "skipped" if baseline_done else f"{time_resolve(depth, freeze=False):.4f}"
        )
        if not baseline_done and float(base) > budget:
            baseline_done = True
        opt = f"{time_resolve(depth, freeze=True):.4f}" if HAS_OPTIMIZE_PLAN else "n/a"
        print(f"{depth:>5} {base:>14} {opt:>18}", flush=True)
