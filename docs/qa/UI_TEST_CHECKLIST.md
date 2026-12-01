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
