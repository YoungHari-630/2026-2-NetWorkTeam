# ROLE 5 — Final Validation Report (working record)

## Baseline

- Repository: `YoungHari-630/2026-2-NetWorkTeam`
- Main baseline: `e373c00a050799f8230df50a9c9f4f3c4b26433e`
- ROLE 4 PR #8: merged.
- `feature/phase2-qa` existed and was identical to main at inspection.
- Prior full-suite result recorded in merged ROLE 4 report: **111 passed, 1 warning**. Not independently rerun in this session.

## Work product

- Three focused pytest modules under `tests/qa/`.
- 20 blind-case observation fixtures across ten broad scenario families, with 4/8/12-router topology fixtures.
- Separate `qa_ground_truth.json` answer key containing injected events and expected diagnoses.
- Test plan, UI checklist, bug register and this report.

## Verification status

| Activity | Status | Evidence |
|---|---|---|
| GitHub repository/main/PR inspection | PASS | GitHub repository metadata and PR #8 metadata |
| Existing docs/source review | PASS | README, API contract, architecture, OSPF public interface, ROLE 1/3/4 reports, routing/OSPF/diagnosis source |
| Existing full pytest suite | NOT TESTED | No local repository checkout or command runner available through this GitHub connection |
| New pytest modules | NOT TESTED | Written against inspected current public interfaces; require local execution |
| JavaScript syntax checks | NOT TESTED | No local Node runtime |
| Browser UI | NOT TESTED | No browser/desktop runtime |
| Kimi API / real Kimi performance | NOT IN SCOPE | ROLE 5 does not call Kimi or claim model results |
| Synthetic data schema/separation | PASS (static review only) | Separate observation and answer-key files; explicit synthetic provenance |

## Dataset integrity

The 20 entries are synthetic QA fixtures, not OSPF engine captures. They exercise the case packaging and answer-key separation workflow. They must not be described as real simulator measurements or used as empirical Kimi performance results. The ground-truth file must remain outside all model-visible prompt bundles. Before research use, the team lead should replay cases with an isolated simulator, capture observations at the stated event/time, review expected evidence and ambiguity, then freeze a versioned answer key.

## Defect status

No newly confirmed runtime defect. The absence of execution evidence is a validation limitation, not a PASS. See `BUG_REPORT.md` and `UI_TEST_CHECKLIST.md`.

## Required local handoff

Run the commands in `TEST_PLAN.md`, fill UI status and attach execution logs. If any test fails, retain its assertion and create a confirmed bug record before changing product code. Do not modify the OSPF engine or relax existing assertions merely to make the suite pass.

## Team lead verification addendum — 2026-12-01 KST

The sections above preserve the original ROLE 5 author's work and its honest
NOT TESTED status. The team lead ran the following checks after fixing the PR.

| Check | Observed result |
|---|---|
| Before fixes: full PR pytest | Collection error: reserved `request` parameter in `tests/qa/test_diagnosis_validation.py:60` |
| Before fixes: focused OSPF test | Failed at `tests/qa/test_routing_edge_cases.py:148`: A's own LSA stayed at sequence 1 after a BD change |
| New QA suite after fixes | **29 passed, 1 warning** |
| Full pytest after fixes | **140 passed, 1 warning**; existing 111 tests retained |
| Fixture replay and quarantine | `python scripts/validate_qa_fixtures.py --check` exited 0; 2 verified normal-state cases, 2 inconsistent, 16 unsupported, all 20 ineligible for research evaluation |
| JavaScript syntax | `node --check` passed for app, phase2, api-adapter, diagnosis and mock-adapter |
| Live HTTP | FastAPI startup succeeded; topology, diagnosis config and route APIs returned 200; A→D cost was 2, then 5 after BD failure, then 2 after recovery |
| Browser | 11 of 25 checklist items observed PASS, 14 NOT TESTED; see `UI_TEST_CHECKLIST.md` |

The one pytest warning comes from the installed Starlette TestClient's
deprecated `anyio.abc.BlockingPortal` alias. The browser console had no errors
in the connected run, but Cytoscape reported pre-existing invalid-style
warnings. No product module, API contract or dependency was changed.

### All 20 evaluation cases

| Cases | Replay result | Evidence |
|---|---|---|
| QX-001, QX-002 | REPLAY_VERIFIED | No events; corrected route costs 2 and 4 and sample time 0 match the OSPF engine. Still public synthetic QA fixtures, not blind research cases. |
| QX-006, QX-012 | INCONSISTENT | AB+AC failures replay, but the recorded route says reachable/cost 7 while the engine reports unreachable; LSA sequence/time and one link fact also differ. A single down-link report cannot justify the claimed locations of both failures. |
| QX-003–005, QX-008–011, QX-014–017, QX-020 | UNSUPPORTED | Declared link IDs do not exist in their referenced topologies; some also omit required recovery or cost context. |
| QX-007 | UNSUPPORTED | Cost-change event lacks a new cost. |
| QX-013, QX-018, QX-019 | UNSUPPORTED | Declared labels are not physical simulator events and lack a replayable triggering action. |

The validator checks topology, initial router/link state, declared event IDs and
parameters, converged OSPF versus physical Dijkstra route, route cost and
reachability, own LSA sequence, virtual time, reported link facts, and physical
fault/partition claims when an event can be replayed. An unsupported event is
not silently mapped to a different failure; observations after it remain
unverified. The manifest records every case and prevents any of them from
being treated as evaluation-eligible.

The answer key is in the same **public** repository as the observations.
Separating files prevents accidental prompt inclusion, but does not make a
private blind dataset. Both the prompt-builder test and a browser-generated
manual Kimi prompt showed no injected-event or ground-truth JSON. A future
strict blind study must use a newly generated, privately held answer key and
engine-captured observations. No real Kimi performance is claimed here.
