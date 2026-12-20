# Phase 2 ROLE 4 개발 보고서 — Kimi 수동 진단 및 비교 평가

작성일: 2026-12-01 · 작업 브랜치: `feature/phase2-llm`

## 1. 기준과 확정 범위

원격 `main`의 `f70add7`에서 ROLE 1 PR #7의 `80eeacf`가 병합된 사실을 확인하고 로컬 `main`을 fast-forward한 뒤 브랜치를 생성했다. 시작 시 미추적 `docs/PHASE2_PR_INTEGRATION_AUDIT.md`, `docs/PROJECT_IMPLEMENTATION_AUDIT.md`, `docs/weekly_reports/`를 보존했다. 작업 전 전체 테스트 기준은 ROLE 1 보고서의 **96 passed**였다.

프로젝트의 확정 조건은 **Kimi 일반 웹 구독권을 이용하는 수동 모드**다. Kimi Open Platform API Key·크레딧이 없으므로 API Provider, Key 관리 UI, 자동 호출·응답 수집, Tool Calling, 자동 대량 실험, 토큰·비용 측정, 브라우저 우회 연동은 구현하지 않았다. Kimi 웹사이트 입력과 응답 복사는 사용자가 수행한다. Mock JSON은 자동화 테스트와 개발 브라우저 검증에만 사용했다.

## 2. 구현 구조와 기존 코드 재사용

| 구성 | 역할 |
| --- | --- |
| `SimulationService.diagnosis_capture()` | ROLE 1의 잠금 안에서 현재 실행 ID, Snapshot, 초기 기준, 라우터 LSA 관측 전이를 원자적으로 복사 |
| `backend/diagnosis/observation.py` | ROLE 2 엔진 Snapshot을 3개 관측 수준으로 필터링하고 추가 읽기 전용 조회를 고정 시점에서 생성 |
| `models.py`, `prompt_builder.py` | Pydantic 진단/요청 형식, 버전 `manual-v1`의 JSON 전용 Kimi 프롬프트 (2026-12-20 `manual-v2`로 요청 제약 명시) |
| `rule_based.py` | Kimi Method B와 동일한 최초 관측치를 쓰는 규칙 기반 Method A |
| `service.py`, `evaluation.py`, `store.py` | 세션 고정, 응답·근거 검증, 물리 정답 평가, SQLite 기록과 방법·출처별 집계 |
| `scenarios.py` | 독립 `SimulationService`를 활용한 4/8/12 라우터 개발 사례 10종 |
| `frontend/diagnosis.js` | ROLE 3 진단 패널과 ROLE 1 FastAPI를 연결; 기존 `window.renderKimiDiagnosis(payload)` 재사용 |

ROLE 2의 OSPF 엔진·Dijkstra·4/8/12 토폴로지는 재작성하지 않았다. `backend/main.py`에 수동 진단 REST 경로를 추가했다. Cytoscape의 클래스 스타일을 실제 Cytoscape stylesheet에 정의해 진단된 링크·라우터와 기존 OSPF 이벤트 강조가 캔버스에 표시되게 했다. 기존 경로·토폴로지 API는 유지한다.

## 3. 관측 제한과 정답 분리

`GET /api/simulation/observations`는 원본 LSA·기록에 원인 단서가 노출될 수 있어 프롬프트에 직접 사용하지 않는다. 새 세션은 전체 상태를 서버 내부에 고정한 뒤 관측치의 허용 필드만 내보낸다. 프롬프트/추가 응답에는 물리 `topology.active`, 직접적인 장애 주입 기록, 자유 형식 이벤트 설명·상세 정보, 시나리오명, 개발 Case ID, 파일명을 넣지 않는다. `case_id`는 정답을 의미하지 않는 무작위 세션 ID다.

Level 1은 모든 SPF 경로와 라우터 자신의 LSA **보고** 상태·비용·전이를 제공해 충분한 증거를 의도적으로 준다. 이 값은 물리 정답이 아니라 라우터 지식이어서 전파 중 오래될 수 있다. Level 2는 최대 두 라우터 경로와 위치를 제거한 이벤트 유형만, Level 3은 한 라우터의 초기/오래된 표·LSDB 버전과 선택적 **검증되지 않은 신고**만 제공한다. 분할 표시는 물리 분할 API가 아니라 라우터 표의 도달 불가 항목에서 계산한다. 추가 정보는 frozen Snapshot의 LSDB·표·LSA 보고 링크 상태·경로 비용·도달성·허용 이벤트·요약 Snapshot만 조회한다. 현재 UI의 후속 변경이 기존 세션을 바꾸지 않는다.

## 4. 규칙 기반 진단과 검증

Method A는 양 끝점의 일치된 down 보고, 비용의 기준 대비 변화, down→up LSA 전이, 관측된 경로 단절을 사용해 링크 장애, 다중 장애, 비용 변경, 복구, 분할을 판정한다. 끝점 보고가 불일치하거나 제한 수준에서 위치 증거가 부족하면 판단을 보류한다. 정상·허위 신고 사례에서는 검증되지 않은 신고를 사실로 단정하지 않는다. 물리 정답은 규칙 진단에 전달하지 않는다.

Kimi JSON은 필수 필드, 상태/유형 조합, 세션 ID, 실제 라우터·링크 ID, 제공된 근거 ID, 읽기 전용 추가 요청과 조회 예산을 검증한다. 오류 원본도 `format_error`, `hallucination`, `evidence_error` 등으로 보존한다. 유효한 구조의 오진은 형식 오류와 분리한다. 자연어 근거가 참조 데이터에서 논리적으로 성립하는지는 자동 확정하지 않고 수동 검토 대상으로 기록한다.

## 5. 수동 모드·추가 정보·비교 실험

웹 UI의 흐름은 **장애 발생 → 수준 선택·시점 고정 → Method A 계산·Kimi 프롬프트 생성 → 사용자가 프롬프트 복사 및 Kimi 웹사이트 입력 → JSON 붙여넣기/파일 불러오기 → 서버 검증·표시·그래프 강조 → 정답 비교·저장**이다. 추가 요청은 JSON으로 받으며 허용된 고정 시점 값을 자동 추출해 같은 Kimi 대화로 복사할 후속 텍스트를 만든다. Method B는 초기 관측만, Method C는 추가 관측 후 제출한다. 추가 조회는 3회·총 10개 항목, 응답 제출은 오류를 포함해 4회로 제한했다.

평가 기록은 Experiment ID, 세션/Case ID, Method A/B/C, 사용자가 입력한 모델명, `provider_mode`, 프롬프트 버전, 관측 수준·데이터, 원문·파싱 응답, 정답, 지표, 추가 조회 수, 사용자가 입력한 두 종류의 시간, 오류 상태를 포함한다. Git에서 제외된 `data/experiments/role4.sqlite3`에 저장하고 JSON/CSV로 내보낸다. `manual_web_unverified`는 사용자가 Kimi 응답이라고 표시한 입력이며, 프로그램은 실제 출처를 인증하지 못한다. `mock_test`는 개발용으로 별도 기록·집계한다. Method A와 B는 동일 최초 관측치, C는 추가 정보 효과를 본다. 지표 계산식과 N/A 기준은 [실험 가이드](../diagnosis-evaluation.md)에 정리했다.

## 6. 새 API

`GET /api/diagnosis/config`, `POST /api/diagnosis/sessions`, `GET /api/diagnosis/sessions/{id}`, `POST /api/diagnosis/sessions/{id}/additional`, `POST /api/diagnosis/sessions/{id}/responses`, 세션별·전체 `/export` 및 `/summary`를 추가했다. 정확한 요청/응답·오류 구조는 [API 계약](../api-contract.md)에 있다. Kimi API Endpoint는 없다.

## 7. 테스트 및 실제 브라우저 검증

최종 자동화 테스트: **111 passed, 1 warning**. 신규 15개는 관측 수준·정답 노출 방지, 고정 시점 추가 조회, 정상/장애/비용/복구/분할/허위 신고 규칙, 비정상 JSON·없는 라우터/링크/근거, 보류, 조회/제출 상한, 다중 장애 Precision/Recall/F1, Mock/수동 출처 분리, SQLite 내보내기, 모든 개발 사례의 실제 엔진 사용, FastAPI 경로와 CSV·집계를 다룬다. 유일한 경고는 기존 Starlette TestClient의 AnyIO `BlockingPortal` deprecation이다. `node --check`와 `git diff --check`도 통과했다.

실제 로컬 FastAPI(:8000)와 정적 웹 서버(:5500)를 띄운 브라우저에서 BD 장애 및 OSPF 재수렴(`#17, t=3, 0 pending`), Level 2 프롬프트 생성·복사, 추가 링크 보고 추출, 현재 시뮬레이션을 한 단계 진행해도 진단 세션이 `#1`에 고정됨, 잘못된 JSON의 `format_error` 거부를 확인했다. 이후 Level 1에서 B/D의 BD down LSA 근거, 규칙 진단, **Mock 출처를 명시한 개발용 응답**의 검증·정답 비교, 결과 JSON 다운로드, BD 링크의 빨간 강조, 한국어/영어 UI, 브라우저 오류 로그 0건을 확인했다. 이 브라우저 결과는 **실제 Kimi 응답 검증이 아니다**.

## 8. 남은 제한과 사용자 실험

- 실제 Kimi 응답을 수집하지 않았으므로 Kimi 정확도·응답 시간·A/B/C 성능 비교 결과는 **미검증**이다. 사용자가 [수동 실험 절차](../diagnosis-evaluation.md)에 따라 실제 Kimi 웹사이트에서 B와 C 응답을 가져와야 한다.
- 진단 세션과 시뮬레이션은 단일 프로세스 메모리다. 재시작하면 미완료 세션은 사라진다. 완료 실험의 SQLite 기록은 남으며 전체 내보내기 API로 읽을 수 있다. 사용자별 격리나 인증은 없다.
- 원본 JSON 출처가 실제 Kimi인지 자동 입증할 수 없다. 모델명·시간은 사용자 기록이며 미입력 시간은 N/A다.
- 자연어 근거의 의미 검증, 복구 조치의 실제 성공률, 동일 추가 관측 예산의 규칙 기반 대조군은 자동화하지 않았다.
- 개발 사례 10종은 최종 평가 데이터가 아니다. ROLE 5 평가 자료는 현재 저장소에서 발견되지 않았다. 최종 정답을 프롬프트·규칙 조정에 사용하지 않아야 한다.
- 교육용 OSPF 단일 영역 엔진 범위를 넘는 실제 패킷·LSA age/checksum·인접성 협상은 제공하지 않는다.

## 9. 명세와 실제 코드에 따른 설계 결정

최초 명세는 API Mode를 선택 사항으로 열어 두었으나 이번 사용자의 최종 조건에서 명시적으로 제외했다. `/api/simulation/observations`도 완전한 정답 차단 계층이 아니므로 새 허용 목록 필터와 세션 고정을 구현했다. Mock은 실제 Kimi 성능 수치에 섞이지 않도록 출처를 별도 기록한다. 진단 평가용 개발 사례는 독립 `SimulationService`에서 생성하고 웹 UI 실행을 건드리지 않는다.
