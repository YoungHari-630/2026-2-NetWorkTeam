# ROLE 5 — QA Test Plan

## Baseline and scope

- Repository: `YoungHari-630/2026-2-NetWorkTeam`
- Baseline main commit: `e373c00a050799f8230df50a9c9f4f3c4b26433e`
- ROLE 4 PR #8: merged to `main` (confirmed from GitHub PR metadata).
- QA branch: `feature/phase2-qa` existed and was identical to main before this change.
- Previous reported full suite: **111 passed, 1 warning** in ROLE 4 PR #8. This is a prior developer-reported result, not a ROLE 5 rerun.

## Existing coverage reviewed

| Area | Existing coverage/evidence | Remaining QA focus |
|---|---|---|
| Dijkstra | `backend/routing/dijkstra.py`; prior ROLE 1/2 tests | self-route, tie-safe assertion, disconnected graph, huge integer cost, independent Floyd–Warshall oracle |
| OSPF engine | `backend/ospf/simulator.py`, `lsdb.py`, `lsa.py`; ROLE 1 integration suite | single-router engine, repeated flap sequence progression, simultaneous failures |
| API/topology | `tests/test_phase2_integration.py` covers presets, custom edit, invalid endpoints/costs, reset, partition | duplicate link ID, unknown route/LSDB/link identifiers, old pending events after structural replacement |
| Diagnosis | `tests/test_diagnosis.py` covers frozen session, source separation, budgets, API and exports | focused Pydantic contract edge cases and unknown-field rejection |
| UI | Historical actual browser checks in `docs/ui-test.md` and ROLE 4 report | no fresh browser session was available in this QA run; use the checklist |

## New test modules

- `tests/qa/test_routing_edge_cases.py`: shortest path edge cases, independent Floyd–Warshall cost oracle, OSPF sequence progression and multi-failure recovery.
- `tests/qa/test_topology_validation.py`: duplicate link IDs, non-mutating API rejection, invalid resource IDs and structural-run event isolation.
- `tests/qa/test_diagnosis_validation.py`: status/type consistency, strict fields, request-specific IDs, batch limits and Mock provenance.

## Execution commands

```bash
python -m pytest -q
python -m pytest tests/qa -q
node --check frontend/app.js
node --check frontend/phase2.js
node --check frontend/api-adapter.js
node --check frontend/diagnosis.js
git diff --check
python scripts/validate_qa_fixtures.py --check
```

`qa_validation_manifest.json` explicitly quarantines every public case from
research evaluation. The validator replays each declared event with the OSPF
engine, checks available route/LSDB/link/ground-truth facts, and rejects stale
replay classifications or a case accidentally marked evaluation-eligible.

## Result recording rules

Record each command's actual exit code and summary. Do not convert an unrun test into PASS. If an existing failure is reproduced, preserve the failing assertion and attach the traceback; do not weaken the test to obtain a green suite. For browser checks use PASS/FAIL/BLOCKED/NOT IMPLEMENTED/NOT TESTED.
