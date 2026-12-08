# Handoff: `LazyFrame.optimize_plan()` prototype (pola-rs/polars#29008)

Written 2026-12-07 for moving to another PC. Continues `polars optimize plan.md`.

## Where things are

- Repo: your fork `Costa-SM/polars` (`origin`). Branch `feat/optimize-plan`, cut from `main` at `b5e509211f`.
- **Nothing is committed or pushed.** All changes are uncommitted in the working tree. Commit and push the branch before leaving this PC, or copy the working tree.
- `target/` and `.venv` were deleted to free disk. Everything must be rebuilt.
- Untracked and not mine: `mock_transform.py` in the repo root. Check whether you want it.
- The agent must not touch `pola-rs/polars` (see AI policy below). Plan: open a PR against your fork's `main` first, iterate, then decide on upstream.

## What changed

| File | Change |
|---|---|
| `crates/polars-plan/src/dsl/iter.rs` | `DslPlanIter` visits each shared `DslPlan::Cache` id once. |
| `crates/polars-lazy/src/frame/mod.rs` | New `LazyFrame::optimize_plan()`. Lowers via `to_alp`, wraps the result as `DslPlan::Cache { input: DslPlan::IR{..}, id: UniqueId::new() }`, sets the cached arena on the new frame. |
| `crates/polars-python/src/lazyframe/general.rs` | `PyLazyFrame.optimize_plan`. |
| `py-polars/src/polars/lazyframe/frame.py` | `LazyFrame.optimize_plan()`, marked `@unstable()`, with a doctest. |
| `py-polars/docs/source/reference/lazyframe/miscellaneous.rst` | API reference entry. |
| `crates/polars-lazy/src/tests/cse.rs` | Two Rust tests: `test_optimize_plan_shares_subplan_in_deep_diamond` and `test_dsl_iter_visits_shared_cache_once`. |
| `py-polars/tests/unit/lazyframe/test_optimize_plan.py` | Six Python tests: parity, deep diamond, 22-step `.cache()` concat, early errors, serialize roundtrip, explain. |
| `bench_optimize_plan.py` (repo root) | Depth-N diamond self-join benchmark, baseline vs `optimize_plan()`. Prints a table. |

## Findings

1. **Sharing a lowered `Node` across parents is unsafe.** The comment on `used_arenas` (`plans/conversion/stack_opt.rs`) says a frozen `DslPlan::IR` node can only be reused once per conversion, because IR passes assume a tree. `IR::Cache` is the only node type built for multiple parents, so shared subplans must go through it.
2. **`.cache()` lowering was already memoized** (`seen_caches`, `dsl_to_ir/mod.rs:625`). The premise in `polars memoize cache.md` does not hold for lowering. The real exponential cost in the #29008 `.cache()` reproducer was `fetch_metadata` walking every path with `DslPlanIter`. The `iter.rs` change fixes it. After the fix, 100 cached concat stages resolve in about 48 ms.
3. **Plain `lf.join(lf)` diamonds are exponential in lowering itself**, with no cache to dedupe. `optimize_plan()` fixes this by inserting a shared boundary.
4. There is no `IR::Hint { Blackbox }` in the codebase. The `Cache` wrapper is currently the barrier.

## Benchmark (debug build, `bench_optimize_plan.py`)

| depth | baseline | `optimize_plan()` |
|---|---|---|
| 12 | 0.66 s | 0.020 s |
| 16 | 10.8 s | 0.038 s |
| 24 | not run (about 4x per +2 depth) | 0.13 s |

Caveat: my very first baseline numbers came from a prebuilt wheel that shadowed my build. The table above is from the repo build. I have **not** re-measured the `.cache()` case with the `iter.rs` change reverted. Do that before quoting a "before" number.

## Test status

- Passed: the 6 new Python tests, 1670 `tests/unit/lazyframe`, 1640 related `tests/unit/operations` and `meta` tests, and all 1362 doctests (`python tests/docs/run_doctest.py`).
- Rust: both new tests passed on earlier runs. The last version of the diamond test (64 MB stack thread) has not been run. **The full `cargo test --all-features -p polars-lazy -p polars-plan` never completed**, so the existing Rust suite is unverified.
- Not run: `make pre-commit` (clippy, mypy, pyrefly, typos, dprint). ruff and `cargo fmt` were run.

## Known gaps and open questions

- `optimize_plan()` only lowers. It does not run the IR optimizer passes, so the name overpromises. Decide whether to run the optimizer, or rename or document it.
- The `Cache` boundary blocks projection and predicate pushdown across it, like `.cache()`. That is a real semantic difference from "just optimize early". Proper fix is probably a Blackbox-style hint.
- Resolution is slightly superlinear, because each stage re-lowers the chain before it.
- Lowering recurses once per stage. The Rust test overflowed a 2 MB thread stack at depth 24 in a debug build, so very deep chains depend on stack size.
- Serialization writes the original DSL only (IR and node are `serde(skip)`), so a roundtrip loses the frozen plan but stays correct.
- The `polars memoize cache.md` task (memoizing `Cache` lowering) is largely moot. The `iter.rs` fix is its real outcome. `polars lf node count.md` (plan-stats API) has not been started.

## Rebuild on the new PC

```bash
git switch feat/optimize-plan
make requirements
make build
```

If `make requirements` fails because `python3-venv` is missing, use `uv venv .venv --python /usr/bin/python3 --seed` and `uv pip install --no-build -r py-polars/requirements-dev.txt`, then `uv pip install maturin cmake ruff`. Then run `uv pip install --no-deps -e py-polars`.

After building, run `uv pip uninstall polars-runtime-64 polars-runtime-compat`. A stale prebuilt runtime otherwise shadows your build (the Makefile does this itself).

Run the benchmark and tests:

```bash
python bench_optimize_plan.py 24
pytest py-polars/tests/unit/lazyframe -n 4
```

Rust tests need `libpython` to link. If the unversioned `libpython3.x.so` is missing, symlink it into a directory and put that on `LIBRARY_PATH`:

```bash
LIBRARY_PATH=<dir with libpython3.x.so> cargo test --all-features -p polars-lazy -p polars-plan
```

Budget about 30 GB of disk for `target/`.

## Next steps

1. Commit and push the branch to your fork, and open a PR against your fork's `main`.
2. Finish the Rust test run and `make pre-commit`.
3. Decide on the optimizer and barrier question above.
4. Re-measure the `.cache()` baseline with `iter.rs` reverted.
5. Write a short comment for #29008, in your own words.

## Upstream contribution rules to remember

- Issue #29008 has no `accepted` label and is unassigned. AI-generated code PRs are only allowed for accepted issues, so don't open an upstream PR yet. Share the numbers in a comment or discussion and ask for the label.
- Agents may not post, comment or open PRs on `pola-rs/polars`. You must do it. State which tool you used and how much.
- Issue comments may be AI-assisted but must be edited by you and kept short.
- A first-time contributor PR needs a screenshot of you running `make test` locally, with the terminal borders visible. Only one open PR at a time.
- PR title format: `feat: Add \`LazyFrame.optimize_plan\``, with an uppercase first letter and no trailing punctuation.
- Disclose AI use in the PR and confirm you reviewed all of it. Code comments must be concise and describe the current code.
