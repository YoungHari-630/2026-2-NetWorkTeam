# Phase 2 ROLE 5 — Quality Assurance & Integration Testing Report

작성 기준: 2026-12-01 (KST)
Repository: `YoungHari-630/2026-2-NetWorkTeam`
작업 브랜치: `feature/phase2-qa`

## 1. 작업 목적 및 범위

ROLE 1 FastAPI 통합, ROLE 2 OSPF/Dijkstra 엔진, ROLE 3 웹 UI, ROLE 4 수동 Kimi 진단/평가 구현을 최신 main 기준으로 독립 검증하기 위한 테스트와 제출 자료를 준비했다. 기존 핵심 엔진과 프론트엔드는 수정하지 않았다. Kimi API 호출이나 실제 Kimi 응답 수집은 수행하지 않는다.

## 2. 기준 커밋 및 GitHub 상태

- 기본 브랜치: `main`
- 기준 커밋: `e373c00a050799f8230df50a9c9f4f3c4b26433e`
- PR #8 (ROLE 4): **merged**
- `feature/phase2-qa`: 작업 시작 시 이미 존재했고 main과 동일 커밋이었다.
- GitHub 연결 계정: `qhrod8022`; 저장소 권한: write.
- 저장소 default branch는 `main`.

현재 연결은 GitHub 원격 저장소를 읽고 쓰는 API 기반이다. 별도 로컬 checkout의 미커밋/미추적 변경, 로컬 `git status`, 실제 `git config user.name/email`은 조회할 수 없었다. 따라서 로컬 변경이 없었다고 단정하지 않는다. GitHub 원격 브랜치 상태만 확인했다.

## 3. 기존 구현 및 테스트 분석

| 범위 | 검토한 구현/자료 | 확인된 기존 검증 |
|---|---|---|
| Dijkstra | `backend/routing/dijkstra.py`, `routing_table.py` | 물리 토폴로지 기준 양방향 양의 정수 비용 경로 계산 |
| OSPF | `backend/ospf/simulator.py`, `lsdb.py`, `lsa.py`, `models.py` | 독립 LSDB, sequence number, LSA flooding, SPF, partition |
| API/서비스 | `backend/main.py`, `backend/simulation/service.py` | `tests/test_phase2_integration.py`의 장애 2→5→2, preset 8/12, 편집, validation, reset, partition, concurrency |
| ROLE 4 | `backend/diagnosis/models.py`, `service.py`, evaluation and scenarios | `tests/test_diagnosis.py`의 frozen session, JSON/ID validation, Mock/manual 분리, query budget, exports |
| UI | `frontend/`, `docs/ui-test.md` | ROLE 1/4 보고서의 과거 브라우저 검증; 현재 ROLE 5 재실행은 별도 필요 |

PR #8의 병합된 ROLE 4 보고서는 전체 테스트 **111 passed, 1 warning**을 기록한다. 이는 이전 담당자의 보고 결과이며 본 세션에서 재실행한 수치가 아니다.

## 4. 신규 자동화 테스트

- `tests/qa/test_routing_edge_cases.py`: source=destination, 동률 최단 경로, 대체 경로 전체 down, 고립 라우터, 단일 라우터, 큰 정수 비용, 미지 라우터 ID, Floyd–Warshall 독립 비용 oracle, 반복 fail/recover sequence 증가, 동시 장애 및 복구.
- `tests/qa/test_topology_validation.py`: 중복 link ID, 오류 응답 후 기존 상태 보존, 미지 router/link API ID, 구조 교체 시 이전 실행 pending event 제거, boolean/non-positive/float/string 비용.
- `tests/qa/test_diagnosis_validation.py`: 응답 상태/장애 유형 일관성, 알 수 없는 필드 거부, 추가 관측 요청별 ID, batch 크기, 관측 수준, Mock 출처.

신규 테스트는 소스코드의 공개 인터페이스를 읽고 작성했다. **아직 실행하지 않았으므로 결과는 NOT TESTED**다.

## 5. OSPF 기본 회귀 기대값

기본 토폴로지의 기존 통합 테스트와 ROLE 1 보고서는 다음 동작을 설명한다.

- 초기 A→D 물리 및 OSPF 비용: 2
- BD 장애 후 물리 Dijkstra 비용: 5
- 장애 직후 LSDB 전파 중 라우터별 OSPF 표가 잠시 다를 수 있음
- 재수렴 완료 후 A→D 비용: 5
- BD 복구 및 재수렴 완료 후 A→D 비용: 2

ROLE 5 신규 반복 장애/복구 테스트는 엔진 sequence number 증가와 재수렴 후 경로 복원을 추가로 검사하도록 작성했다. 실행 결과는 아직 없다.

## 6. 장애 진단 평가 데이터

`data/evaluation/qa_cases.json`에 20개 blind-case fixture를 만들었다. 정상, 단일/다중 링크 장애, 비용 변경, 복구, 분할, 일시적 LSDB 차이, 허위 신고, 정보 부족, 상충 관측을 각 2개씩 배치했다. 4/8/12 라우터 topology fixture를 참조한다.

정답·주입 이벤트·기대 진단은 `data/evaluation/qa_ground_truth.json`으로 분리했다. 두 파일의 Case ID는 불투명한 QA 식별자다. 관측 데이터 파일에는 fault label이나 injected event를 넣지 않았다.

**중요:** 현재 20건은 모두 `synthetic_fixture_not_simulation_capture`로 명시한 합성 데이터다. 실제 OSPF 엔진에서 재현·캡처한 실험 데이터가 아니다. Kimi 프롬프트 개선 또는 연구 성능 수치에 사용하지 말고, 팀 리더가 엔진 replay 및 관측/정답 검토를 마친 후 최종 평가 세트로 승격해야 한다.

## 7. UI 및 브라우저 검증

본 세션에는 로컬 실행 터미널, Node 런타임, 브라우저/데스크톱 조작 기능이 제공되지 않았다. 따라서 실제 웹 UI 재검증은 **NOT TESTED**다. 이전 ROLE 1/4 보고서와 `docs/ui-test.md`의 과거 기록은 참고 근거로 보존한다. ROLE 5의 현재 검증 결과로 재표기하지 않는다.

상세 항목은 `docs/qa/UI_TEST_CHECKLIST.md`에 있으며 25개 항목 모두 현재 ROLE 5 상태를 NOT TESTED로 시작한다.

## 8. 버그 및 개선 사항

실제 프로그램을 실행해 재현한 신규 버그는 없다. 이는 무결함 판정이 아니다. 합성 평가 사례를 실제 엔진에서 replay해야 하는 작업, 모바일/좁은 화면 및 서버 재시작 후 UI 재검증을 follow-up으로 남겼다. 자세한 내용은 `docs/qa/BUG_REPORT.md`.

## 9. 미검증 항목 및 팀 리더 인계

1. 로컬에서 전체 pytest 및 신규 `tests/qa` 실행.
2. Node syntax check와 `git diff --check`.
3. FastAPI와 정적 프론트 서버를 켜고 UI 체크리스트 수행.
4. 합성 20개 사례를 독립 SimulationService로 재현하고 관측 데이터/expected evidence를 재검토.
5. `qa_ground_truth.json`을 진단 프롬프트·개발용 입력 패키지에서 분리 유지.
6. 테스트 실패가 있으면 assertion을 완화하지 말고 재현 로그와 함께 버그 보고.

## 10. 제출 파일

- `tests/qa/test_routing_edge_cases.py`
- `tests/qa/test_topology_validation.py`
- `tests/qa/test_diagnosis_validation.py`
- `data/evaluation/qa_cases.json`
- `data/evaluation/qa_ground_truth.json`
- `docs/qa/TEST_PLAN.md`
- `docs/qa/UI_TEST_CHECKLIST.md`
- `docs/qa/BUG_REPORT.md`
- `docs/qa/FINAL_VALIDATION_REPORT.md`
- `docs/progress/PHASE2_ROLE5_REPORT.md`

## 11. 최종 판정

GitHub 코드/문서 조사와 제출 자료 작성은 수행했다. 자동화 테스트 및 브라우저 검증 실행은 현재 연결 환경에서 불가능하여 NOT TESTED로 남긴다. 본 보고서는 실제 실행을 과장하지 않으며, 팀 리더가 재현 가능한 최종 검증을 마칠 수 있도록 테스트 코드·합성 평가 패키지·체크리스트·보고서를 제공한다.

## 12. 팀장 보완 검증 (2026-12-01 KST)

이 절은 위 ROLE 5 담당자의 원래 제출 기록과 별개로, 팀장이 PR #9의 실패를 재현하고 수정한 결과다. 위 절의 `NOT TESTED` 표시는 담당자의 원래 실행 상태를 뜻하며 소급하여 PASS로 바꾸지 않는다.

- `test_diagnosis_validation.py`: pytest 예약 이름 `request`를 `observation_request`로 바꾸고 기존 검증 조건을 유지했다.
- `test_routing_edge_cases.py`: BD 장애·복구 때 B/D 자체 LSA의 시퀀스 증가와 A의 LSDB에 전파된 B/D LSA를 검사한다. A 자체 LSA는 변하지 않는다는 별도 검증을 추가했다. OSPF 엔진은 수정하지 않았다.
- `qa_cases.json`: QX-001의 A→D 비용을 7→2, QX-002의 R1→R8 비용을 24→4로 고치고 두 사례의 초기 LSDB 샘플 시간을 0으로 맞췄다.
- `scripts/validate_qa_fixtures.py`로 20개 전체를 실제 엔진에 대조했다. **재생 일치 2건(QX-001/002), 불일치 2건(QX-006/012), 선언 이벤트 재생 불가 16건**이다. 불일치·재생 불가 사례는 원본 기록을 임의로 재작성하지 않고 `qa_validation_manifest.json`에 사유별 상태를 기록했다.
- **20건 모두 연구 평가 사용 금지**다. 두 정상 사례도 공개된 정답과 함께 제공되므로 엄격한 블라인드 평가 자료가 아니다. 프롬프트 생성 경로에 공개 정답 파일이 들어가지 않는지 자동화 테스트와 실제 브라우저 생성 프롬프트로 확인했다. 향후 블라인드 연구에는 새 비공개 정답 세트가 필요하다.
- 수정 후 신규 QA **29 passed, 1 warning**, 전체 **140 passed, 1 warning**이다. 기존 main의 111개 검증은 삭제·완화하지 않았다. JavaScript 5개 파일 구문 검사와 실제 HTTP의 기본 A→D 비용 2→5→2가 통과했다.
- 브라우저 체크리스트는 **11 PASS / 14 NOT TESTED**다. 실제 브라우저에서 4/8/12 라우터 표시, 장애·재수렴·복구, 라우팅 테이블·LSDB, 언어 전환, 서버 연결 복구 및 프롬프트 생성·복사를 확인했다. 수동 Kimi 실제 응답, 화면 편집·내보내기·좁은 화면 등 미실시 항목은 PASS로 표시하지 않는다. 세부 근거는 `docs/qa/FINAL_VALIDATION_REPORT.md` 및 `UI_TEST_CHECKLIST.md`에 있다.
