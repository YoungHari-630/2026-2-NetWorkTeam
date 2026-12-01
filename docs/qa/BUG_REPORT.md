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
