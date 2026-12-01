# ROLE 5 — Bug and Improvement Register

## Confirmed defects

No new defect was confirmed by executing the application in this ROLE 5 session. This is **not** a claim that the application is bug-free; local runtime and browser execution were unavailable.

## Follow-up verification items (not confirmed bugs)

| ID | Severity | Item | Evidence/status | Recommended action |
|---|---|---|---|---|
| QA-FU-01 | Low | Browser layout at narrow/mobile viewport | NOT TESTED in this session | Run UI-22 and attach screenshots if any clipping/overflow appears |
| QA-FU-02 | Low | Browser Console/Network after server restart | Historical ROLE 1/4 checks exist; not repeated | Run UI-20/21 on final commit |
| QA-FU-03 | Medium | Validate synthetic evaluation fixtures against actual engine output | Dataset explicitly marked synthetic | Replay each case with an isolated SimulationService; replace synthetic observations only with captured, reviewed evidence |
| QA-FU-04 | Medium | Preserve separate restricted answer key | Files are split; repository permissions still govern access | Keep answer-key path out of prompt bundles and restrict access to team lead |

## Known product limitations (documented, not newly discovered)

- OSPF implementation is an educational single-area event model, not a full wire-protocol implementation.
- The backend simulation state is a single in-process shared instance; unfinished diagnosis sessions are not restart-persistent.
- Manual Kimi response provenance cannot be cryptographically authenticated by the application.
- Actual Kimi model performance was not measured by ROLE 4 and is outside ROLE 5 scope.

Do not create a bug issue from a follow-up item until the failure is reproduced. For a confirmed bug, add reproduction steps, expected/actual result, environment, relevant file/line, logs or screenshot, severity and retest status.

## Team lead addendum — confirmed PR #9 QA defects (2026-12-01)

These entries were confirmed after the original ROLE 5 submission. They are
QA artifact defects, not product-engine defects.

| ID | Severity before fix | Reproduction and cause | Resolution / retest |
|---|---|---|---|
| QA-PR9-01 | High | Full pytest collection failed at `tests/qa/test_diagnosis_validation.py:60` because `request` is a reserved pytest fixture name. | Renamed the parameter without altering assertions; full suite 140 passed. |
| QA-PR9-02 | High | BD failure test expected A's own LSA sequence to rise, although only link endpoints B/D originate the change. | Check B/D own sequences and their installation in A's LSDB; QA suite 29 passed. |
| QA-PR9-03 | High | QX-001 and QX-002 normal-route costs were 7/24 instead of engine values 2/4; other fixtures contained unsupported events and inconsistent observations. | Corrected two replayable normal cases; classified all 20 in `qa_validation_manifest.json`, with 18 unreconciled and all 20 barred from research evaluation. |

Browser Cytoscape invalid-style warnings and the Starlette TestClient
deprecation warning were observed, but are not newly introduced by this QA PR.
