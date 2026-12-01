# Phase 2 — ROLE 1 FastAPI·OSPF·Frontend 통합 보고서

- 작업일: 2026-11-30~12-01 (KST)
- 작업 브랜치: `feature/phase2-backend`
- 기준 커밋: `16019d0` (PR #5 병합); 직전 `aa2afee` (PR #6 병합)
- 결론: **ROLE 2 엔진과 ROLE 3 화면을 실제 FastAPI 상태로 연결했다.** 4/8/12개 및 사용자 정의 토폴로지의 장애·복구, 비용 변경, LSA/LSDB/SPF 재수렴을 브라우저에서 조작·관찰했다. Kimi 진단은 구현 범위 밖이다.

## 1. 시작 상태와 보존

작업 전 `main`은 `ecd06f8`이었다. `git fetch origin main`으로 원격 최신 `16019d0`을 가져와 `git merge --ff-only origin/main`으로 로컬 `main`을 동기화하고, 그 커밋에서 요구한 이름의 브랜치를 만들었다. 로그에서 PR #6의 병합 커밋 `aa2afee`, PR #5의 병합 커밋 `16019d0`을 확인했다. 원격 브랜치 변경, push, PR 병합은 수행하지 않았다.

시작 당시 미추적 `docs/PHASE2_PR_INTEGRATION_AUDIT.md`, `docs/PROJECT_IMPLEMENTATION_AUDIT.md`, `docs/weekly_reports/`를 보존했다. 감사 보고서는 PR 제출 시점의 기록으로 읽었고, 최신 main의 실제 소스와 ROLE 2·3 개발 보고서, `docs/ospf/public-interface.md`, `docs/frontend/phase2-api-needs.md`를 대조했다. PR 통합 직후 기존 전체 테스트는 **78 passed, 1 warning**이었다.

## 2. 기존 코드 재사용과 설계 차이

| 영역 | 재사용한 팀원 구현 | ROLE 1 통합 결정 |
| --- | --- | --- |
| OSPF | ROLE 2 `backend/ospf/`의 이벤트 큐, 독립 LSDB, LSA Flooding, SPF, 수렴/분할, Snapshot | 엔진 구현은 변경하지 않고 `SimulationService`에서 직접 호출 |
| 경로 | 기존 `backend/routing/dijkstra.py`, 엔진이 쓰는 라우팅 표 계산 | `/api/route`는 기존 물리 그래프 Dijkstra로 보존; 라우터별 표는 LSDB 기반 SPF를 별도 API로 제공 |
| 토폴로지 | ROLE 2의 `basic.json`, `ring8.json`, `mesh12.json` | 파일을 재사용해 서버 preset 구성; 프론트의 별도 mock preset은 사용하지 않음 |
| 화면 | ROLE 3의 Cytoscape 그래프, 편집기, 로그·표·LSDB 패널, 한국어/영어, Kimi 표시 함수 | 디자인을 보존하고 데이터 공급원을 서버 OSPF API로 교체 |
| Mock 유틸리티 | `TopologyMockAdapter` | 토폴로지 복사·입력 검증에만 사용; 실제 OSPF 결과를 생성하지 않음 |

명세서는 `LinkManager`와 엔진을 통합하되 가능한 한 엔진을 단일 기준으로 쓰도록 제안했다. 실제로 `LinkManager`의 별도 상태를 FastAPI에서 제거하고 `OSPFSimulator`가 물리 토폴로지와 프로토콜 상태를 함께 소유하게 했다. 기존 `LinkManager` 파일·테스트는 삭제하지 않았다. `RLock`으로 동시 요청의 상태 전이를 직렬화했다.

엔진의 링크 메서드는 **예약만** 하지만 기존 `/api/links/toggle`은 호출 직후 링크 상태를 반환해야 한다. 따라서 서비스가 예약 직후 물리 변경 이벤트 한 개를 처리한다. 후속 LSA·SPF는 대기열에 남아 Next/Play/Run으로 진행된다. 구조 편집은 이전 이벤트를 새 그래프에 적용할 수 없으므로 새 실행으로 초기화하고, 장애·복구·비용 변경은 현재 실행의 사건으로 유지한다. 빈 custom 편집 화면은 저장되나 OSPF 실행은 차단한다.

## 3. 추가·수정 파일

| 파일 | 변경 내용 |
| --- | --- |
| `backend/simulation/service.py` (추가) | 엔진 단일 상태, preset/편집, REST 어댑터, 단계별 Snapshot, legacy 링크 이력, ROLE 4 관측치 |
| `backend/main.py`, `backend/models.py` | FastAPI 라우트·요청 모델·CORS 확장; 기존 5개 라우트 호환 유지 |
| `frontend/phase2.js` | 서버 preset/편집, 실제 라우터별 표·LSDB, 실제 큐 Next/Play/Pause, 이력·수렴·분할·시간 표시 |
| `frontend/app.js`, `frontend/api-adapter.js` | API 오류 시 가상 경로 대체 제거, 구성 가능한 API 주소 |
| `frontend/index.html`, `frontend/style.css` | 서버 preset·상태 배지 및 OSPF 이벤트 강조 |
| `tests/test_phase2_integration.py` (추가) | 18개 API·OSPF 통합 및 회귀 테스트 |
| `README.md`, `frontend/README.md`, `docs/api-contract.md`, `docs/architecture.md`, `docs/ui-test.md` | 현재 실행법·계약·설계·실제 브라우저 결과로 갱신 |
| `docs/frontend/phase2-api-needs.md`, `docs/ospf/public-interface.md` | 기존 인계 문서가 과거 시점의 기록임을 표시하고 현재 계약 링크 추가 |

## 4. 실제 FastAPI 목록과 데이터 어댑터

| 용도 | Method와 endpoint |
| --- | --- |
| 기존 호환 | `GET /api/topology`, `POST /api/route`, `POST /api/links/toggle`, `POST /api/reset`, `GET /api/simulation/events` |
| 토폴로지·비용 | `GET /api/topologies`, `POST /api/topology/select`, `PUT /api/topology`, `POST /api/links/cost` |
| 라우터 관측 | `GET /api/routers/{router_id}/routes`, `GET /api/routers/{router_id}/lsdb` |
| 시뮬레이션 | `GET /api/simulation/snapshot?step=N`, `GET /api/simulation/history`, `POST /api/simulation/start`, `POST /api/simulation/step`, `POST /api/simulation/run`, `POST /api/simulation/reset`, `GET /api/simulation/convergence`, `GET /api/simulation/partition` |
| ROLE 4 관측 | `GET /api/simulation/observations` |

구체적인 요청·응답 JSON, 오류 코드, CORS는 [API 계약](../api-contract.md)에 정리했다. 엔진 표의 `cost`만 REST 표의 `total_cost`로 변환한다. 기존 `/api/route`의 `total_cost`·`reachable`·`path` 형식은 그대로다. 실제 엔진 이력은 `record_id,time,event_type,router_id,caused_by,description,details`를 보존하고 `step,related_link,origin_router_id`를 더한다. 기존 `/api/simulation/events`는 `link_failed/link_restored`만 내는 호환 경로다. 새 `/history`의 `link_failure/link_recovery`와 혼동하지 않는다.

`step`은 처리한 **큐 이벤트 수**, `time`은 **가상 시뮬레이션 시간**, `record_id`는 한 이벤트에서 여러 건 나올 수 있는 **기록 ID**다. 브라우저의 Play 속도는 화면 타이머다. REST 응답의 LSDB와 Snapshot은 복사본이며 과거 `?step=N`은 처리 시점의 저장된 상태를 반환한다.

## 5. Mock 전환과 브라우저 검증

8/12개 그래프와 custom 편집은 서버 preset/`PUT /api/topology`로 전환했다. 라우터별 표는 더 이상 목적지마다 `/api/route`를 반복 호출하지 않으며, 실제 `/routes`를 사용한다. LSDB의 sequence·광고 링크·상태·시각은 `/lsdb`에서 읽는다. 이벤트 로그는 `/history`, 시간·분할·수렴·대기열은 `/snapshot`으로 표시한다. 링크 장애/복구와 비용 변경은 실제 엔진 큐를 시작한다. 화면의 링크·라우터 강조는 처리된 OSPF 기록에 따른다. 서버 오류 시 기존 예시 경로를 계산 성공처럼 보여 주던 fallback을 제거했다.

FastAPI와 정적 HTTP 서버를 실제로 실행한 브라우저에서 다음을 확인했다.

| 시나리오 | 실제 관찰 |
| --- | --- |
| 기본 4개, BD 장애·복구 | A→D 비용 `2→5→2`; 링크 변경 직후 Dijkstra와 A의 OSPF 표가 잠시 다르고, B의 LSA seq 2와 A의 seq 1이 공존. 이후 LSA 전달·LSDB 갱신·SPF·재수렴 표시 |
| ring8 | 서버의 8개 라우터·10개 링크, 장애·복구 및 재수렴; 0.5× Play를 `#3`, 5 pending에서 Pause하고 1.8초 뒤에도 단계 유지 |
| mesh12 | 서버의 12개 라우터·16개 링크, SEL-SUW 장애·복구 및 서울 LSA seq 증가 |
| custom | 빈 편집 화면에서 X/Y 및 비용 3 링크 생성, 서버 SPF 표 비용 3; 장애 시 분할·경로 단절, 복구 후 재연결·경로 복원 |
| 비용 | custom 링크 3→7 변경 직후 물리 비용 7·OSPF 표 3; 후속 LSA·SPF 뒤 표 7 |
| JSON | 현재 custom 서버 토폴로지를 파일로 내보내고 `basic.json`을 가져와 서버의 4개 라우터·4개 링크와 SPF 표 확인 |
| 언어·Console | 한국어/영어 UI 및 현재 상태 메시지 전환 확인; 브라우저 error 로그 0건 |
| 서버 중단·복구 | 중단 시 Example mode와 Server unavailable을 표시하고 계산·편집·재생을 막음. 표·LSDB에 연결 필요 문구 표시; 서버 재시작 뒤 새로고침으로 실제 API·표·LSDB 복귀 |

자세한 조작 기록은 [UI 테스트](../ui-test.md)에 남겼다. 엔진에서 온 자유 형식 이벤트 `description`은 영어 원문으로 표시된다.

## 6. 자동화 테스트와 회귀

- 기존 통합 전: **78 passed, 1 warning**.
- 작업 후 `.venv\Scripts\python.exe -m pytest -q`: **96 passed, 1 warning in 1.85s** (최종 재실행). 유일한 경고는 Starlette TestClient의 AnyIO `BlockingPortal` deprecation이다.
- 신규 18개: `2→5→2`, 기존 이벤트 호환, 큐 한 단계와 과거 Snapshot·방어 복사, `/simulation/start`의 물리 이벤트 처리, 일시적 LSDB 불일치, ring8/mesh12, 빈·custom 구조 편집, 잘못된 그래프 6종, 비용 이벤트, 분할·복구, 두 reset 의미, ROLE 4 관측 분리, 동시 토글.
- `node --check` 네 JS 파일(`app.js`, `phase2.js`, `api-adapter.js`, `mock-adapter.js`) 모두 통과. `git diff --check`에서 공백 오류 없음(Windows 줄 끝 변환 안내만 출력).
- 기존 Dijkstra 물리 경로 계산과 API 응답 형식은 회귀 테스트를 통과했다. 새로운 표는 OSPF 라우터 지식에 따른 결과이므로 전파 도중 Dijkstra와 차이가 나는 것이 의도된 동작이다.

## 7. ROLE 4 인계

진단 입력은 `GET /api/simulation/observations`에서 읽는다. 예: `curl http://127.0.0.1:8000/api/simulation/observations`. 응답에는 `step,time,lsdbs,routing_tables,convergence,partition,event_history`가 있으며, 물리 `topology`와 직접적인 `link_failure`, `link_recovery`, `link_cost_change`, `link_change_ignored` 제어 기록을 제외한다. LSA와 SPF 기록은 관측 가능 정보로 남는다. 전체 실험 정답·재현에는 별도 `GET /api/simulation/snapshot?step=N`과 `/api/topology`를 사용한다. 진단 결과 표시 함수는 `window.renderKimiDiagnosis({type,location,evidence,more_info_needed,uncertainty,recovery_suggestion})`다. ROLE 1은 이를 호출하는 Kimi API·프롬프트·진단기·평가기를 만들지 않았다.

## 8. 남은 범위와 제한

- 단일 프로세스의 한 공유 시뮬레이션이다. 사용자별 세션, 영속 저장, 다중 프로세스 상태 동기화는 없다. 시점별 Snapshot을 모두 메모리에 두므로 아주 긴 실행에는 제한이 필요하다.
- UI에는 과거 Snapshot을 조회하는 되감기 제어가 없다. 과거 상태는 REST `?step=N`으로 조회 가능하며 API 테스트를 통과했다.
- 엔진 이벤트 설명은 영어 문장이다. UI의 제어·상태·이벤트 유형은 한국어/영어로 바뀐다.
- 서버 단절 후 자동 재연결 폴링은 없다. 서버가 다시 켜지면 화면을 새로고침하거나 토폴로지를 다시 선택해 재연결할 수 있다. 단절 중에는 예시 그래프만 표시하고 실제 계산·편집·재생을 중단한다.
- 단일 영역 교육용 OSPF 모델이다. 실제 OSPF 패킷, LSA age/checksum, 인접성 협상은 엔진 범위 밖이다.

ROLE 1 변경은 `feature/phase2-backend`의 로컬 커밋으로 GitHub 제출을 준비한다. 원격 push나 PR 병합은 사용자 승인 전까지 수행하지 않는다.
