# ROLE 5 — Manual Browser Verification Checklist

**Execution status for this ROLE 5 session: NOT TESTED.** The current connected GitHub workspace exposes repository read/write operations but no local browser session, running FastAPI process, or interactive desktop. Historical browser results remain in `docs/ui-test.md` and `docs/progress/PHASE2_ROLE4_REPORT.md`; they are not re-labelled as ROLE 5 execution.

## How to run

1. From repository root: `python -m uvicorn backend.main:app --reload`
2. In another terminal: `python -m http.server 5500`
3. Open `http://127.0.0.1:5500/frontend/`.
4. Open browser Developer Tools; keep Console and Network visible.
5. Record browser/OS, commit SHA, viewport, API URL and date before testing.

## Status definitions

- **PASS** — performed in the current session and observed correct.
- **FAIL** — performed and observed incorrect; create a Bug ID.
- **BLOCKED** — could not perform because a dependency/environment was unavailable.
- **NOT IMPLEMENTED** — source/contract confirms the capability is absent.
- **NOT TESTED** — no execution evidence.

## Checklist

| ID | Check | Expected observation | ROLE 5 status |
|---|---|---|---|
| UI-01 | Default graph | A/B/C/D and four links appear | NOT TESTED |
| UI-02 | 8-router preset | All 8 routers and links visible | NOT TESTED |
| UI-03 | 12-router preset | All 12 routers and links visible | NOT TESTED |
| UI-04 | Zoom, fit, pan | Graph remains usable and labels legible | NOT TESTED |
| UI-05 | Link cost labels | Costs remain readable at normal zoom | NOT TESTED |
| UI-06 | Router add/delete | Server topology updates; invalid IDs show errors | NOT TESTED |
| UI-07 | Link add/delete/cost | Server and graph remain consistent | NOT TESTED |
| UI-08 | JSON export/import | Round-trip preserves router/link IDs, costs and active flags | NOT TESTED |
| UI-09 | Invalid JSON import | Clear validation error; prior topology remains intact | NOT TESTED |
| UI-10 | BD failure | Physical A→D route changes from 2 to 5 | NOT TESTED |
| UI-11 | OSPF propagation | Router-local LSDB/SPF may differ transiently | NOT TESTED |
| UI-12 | Reconvergence | A→D OSPF cost becomes 5 after run completes | NOT TESTED |
| UI-13 | BD recovery | A→D route returns to cost 2 after convergence | NOT TESTED |
| UI-14 | Router LSDB/routes | Selected router's actual server state is displayed | NOT TESTED |
| UI-15 | Event log/filter | Event ordering and filters are coherent | NOT TESTED |
| UI-16 | Play/Pause/Next | Queue advances/pauses one event as labelled | NOT TESTED |
| UI-17 | Playback speed/time | Display delay is not confused with virtual time | NOT TESTED |
| UI-18 | Partition/repair | Disconnected state and restored reachability are visible | NOT TESTED |
| UI-19 | Korean/English | Labels and controls switch language | NOT TESTED |
| UI-20 | API unavailable/restart | Failure is explicit; refresh after restart recovers | NOT TESTED |
| UI-21 | Console/Network | No uncaught errors or unexpected failed requests | NOT TESTED |
| UI-22 | Responsive layout | Panels and graph remain usable at narrow viewport | NOT TESTED |
| UI-23 | Diagnosis session freeze | Later network edits do not alter captured observations | NOT TESTED |
| UI-24 | Mock vs manual source | Mock is clearly labelled and not mixed with manual Kimi | NOT TESTED |
| UI-25 | JSON/CSV export | Downloaded results match stored session data | NOT TESTED |

## Historical evidence (not a ROLE 5 retest)

The merged ROLE 1/ROLE 4 reports describe browser execution for the basic, ring8, mesh12, custom topology, link fail/recover, reconvergence, JSON import/export, language switching, server interruption and diagnosis workflow. Consult those dated records for prior evidence. A fresh ROLE 5 sign-off still requires running this checklist against the final candidate commit.

## Team lead browser run — 2026-12-01 KST

The original ROLE 5 status column above remains the author's NOT TESTED
record. The team lead served this PR worktree at `127.0.0.1:8770/frontend/`
with FastAPI at `127.0.0.1:8000` and checked these items in the in-app browser.
The result is **11 PASS / 14 NOT TESTED**; untested compound checks are not
promoted to PASS because only one substep worked.

| ID | Team lead status | Direct observation or remaining work |
|---|---|---|
| UI-01 | PASS | Basic graph visibly showed A/B/C/D and four weighted links. |
| UI-02 | PASS | Selecting ring8 showed 8 routers and 10 active links. |
| UI-03 | PASS | Selecting mesh12 showed 12 routers and 16 active links. |
| UI-04 | NOT TESTED | Zoom in/out and fit were clicked; pan and full label-legibility check remain. |
| UI-05 | PASS | Basic link cost labels 1, 2, 1, 3 were legible in the browser screenshot. |
| UI-06 | NOT TESTED | Add/delete and invalid-ID UI flow remain. |
| UI-07 | NOT TESTED | Link edit/delete and cost UI flow remain. |
| UI-08 | NOT TESTED | JSON export/import round-trip remains. |
| UI-09 | NOT TESTED | Invalid JSON import remains. |
| UI-10 | PASS | Selecting BD and failing it changed the browser's calculated A→D route from 2 to 5 via A→C→D. |
| UI-11 | NOT TESTED | One step originated B#2; simultaneous router-local LSDB divergence was not compared visually. |
| UI-12 | PASS | Play reached zero pending events, reconvergence complete, and A's OSPF table showed D cost 5. |
| UI-13 | PASS | Recovering BD and playing to idle restored A's OSPF D cost 2. |
| UI-14 | PASS | A's server-backed route rows and per-origin LSDB rows were visible. |
| UI-15 | NOT TESTED | Event ordering was visible; filters were not exercised. |
| UI-16 | NOT TESTED | Next and Play advanced events; Pause was not exercised. |
| UI-17 | NOT TESTED | Speed and virtual-time distinction were not tested. |
| UI-18 | NOT TESTED | Partition/repair was not performed in the browser. |
| UI-19 | PASS | Korean-to-English and English-to-Korean UI switching worked. |
| UI-20 | PASS | With API unavailable, UI showed an explicit connection error and disabled actions; after starting API and reloading, it showed server connected and restored controls. |
| UI-21 | PASS | No browser console errors after connection; HTTP API requests returned 200. Cytoscape emitted existing invalid-style warnings. |
| UI-22 | NOT TESTED | Narrow viewport was not checked. |
| UI-23 | NOT TESTED | A manual diagnosis session was created, but freeze-after-edit behavior was not exercised. |
| UI-24 | NOT TESTED | Manual and Mock labels were visible; source separation on submission was not exercised. |
| UI-25 | NOT TESTED | JSON/CSV download comparison was not exercised. |

The generated manual Kimi prompt contained a case ID and observation JSON but
no `injected_events` or `ground_truth` JSON. The UI displayed “copied” after
the prompt-copy action. No Kimi website submission or real model response was
performed. Complete the remaining 14 checks before a final presentation or
research sign-off.
