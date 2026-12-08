# Phase 3 — Role 2 Report: Network Resilience and Performance Analysis

**Project:** OSPF/Dijkstra Routing Reconvergence Simulator and Visualizer
**Date:** 2026-12-02
**Branch:** `feature/phase3-analysis` (created from `main` at `e373c00`)

## 1. Summary

A lightweight analysis layer was added in `backend/analysis/`. It reuses the
existing simulator outputs and does not change the simulation engine.

| Feature | Status |
| --- | --- |
| A. Reconvergence performance metrics | Done |
| B. Network connectivity analysis | Done |
| C. Critical link analysis | Done |
| D. One-step recovery priority (optional) | Done |
| Automated tests | 42 new tests, all passing |
| Integration documentation | [`docs/analysis/README.md`](../analysis/README.md) |

## 2. Baseline and results

- Baseline on `main` (`e373c00`): `python -m pytest -q` → **140 passed**.
- After this work: **182 passed** (140 existing + 42 new), 0 failed. The 30
  warnings are pre-existing FastAPI/Starlette deprecation notices.
- No existing test was changed or removed.

## 3. Files

### Added

| File | Purpose |
| --- | --- |
| `backend/analysis/__init__.py` | Public exports |
| `backend/analysis/metrics.py` | Feature A |
| `backend/analysis/connectivity.py` | Feature B and routing-view consistency |
| `backend/analysis/resilience.py` | Features C and D |
| `backend/analysis/demo.py` | CLI demo and example generator |
| `tests/test_analysis.py` | Tests |
| `docs/analysis/README.md` | Metric definitions, ranking rules, limitations, integration interface |
| `docs/analysis/examples/*.json` | Generated example inputs and outputs |
| `docs/progress/PHASE3_ROLE2_REPORT.md` | This report |

### Modified

- `README.md`: one link to the analysis documentation.

Not modified: `backend/ospf/*`, `backend/routing/*`,
`backend/simulation/*`, `backend/main.py`, the frontend.

## 4. Design decisions

- **Episode boundaries** come from the simulator itself. Records are
  attributed to an episode by history order, so same-timestamp events follow
  the simulator's processing order. Derived episodes are cross-checked
  against `convergence.reconvergence_episodes`
  (`matches_simulator_episodes`).
- **Separate counters** for LSA generation, transmission, reception,
  successful LSDB installation, rejection and drop. They are never summed.
- **Routing-table changes** use the simulator's `routing_table_update`
  records (emitted only when the table content differs). Both "changed at
  least once" and "net change over the episode" are reported, so flapping
  is visible.
- **Post-convergence activity** (late duplicate LSAs) is reported separately
  and never extends the reconvergence duration.
- **Virtual time only.** Every metric is labelled
  `"virtual simulation time units"`.
- **Physical vs routing view.** Connectivity uses active physical links;
  `routing_consistency` measures temporary OSPF inconsistency separately.
- **No infinite costs.** Unreachable pairs are excluded from cost sums;
  averages with no comparable pair are `null`.
- **Deterministic ranking** with a unique `rank` and a shared `impact_rank`
  for equal impacts.

## 5. Known limitations

- Critical-link analysis evaluates single-link failures only.
- Recovery priority is a one-step marginal recommendation, not an optimal
  multi-step plan; benefits are not additive (a link's benefit can grow
  after another link is recovered). It never recovers a link.
- About the requirement "a zero-improvement candidate may become useful
  after another recovery": under this model this is not possible for
  reachability or path cost. A zero-improvement link already joins two
  connected routers with a cost not lower than their shortest path, and
  recoveries only shorten paths. Such a link can still add redundancy
  against future failures, which this analysis does not measure. The
  documentation states this precisely and the test suite covers the related
  case where a positive benefit grows after another recovery.
- Router failures, multi-area OSPF and real packet timing are out of scope.

## 6. Handover to ROLE 1

- API routes, request/response models and the benchmark runner are ROLE 1's
  responsibility. Suggested read-only routes and the exact function inputs
  are in [`docs/analysis/README.md`](../analysis/README.md#1-integration-interface-for-role-1).
- Function names and file names follow the proposed contract and can still
  be renamed if ROLE 1 prefers other names.
- Malformed topologies raise `ValueError`; an empty canvas is accepted.
