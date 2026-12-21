# OSPF/Dijkstra Routing Reconvergence Simulator

Ping Pong 팀의 교육용 링크 상태 라우팅 시뮬레이터입니다. 브라우저에서 네트워크를 선택·편집하고 링크 장애, 복구, 비용 변경을 일으킨 뒤 OSPF 유사 LSA 전파와 라우터별 LSDB·SPF·경로 재수렴을 단계별로 볼 수 있습니다.

## 현재 구현

| 기능 | 상태 |
| --- | --- |
| 기본 4개, ring8, mesh12 토폴로지 | 서버에서 실행 가능 |
| 사용자 정의 토폴로지, 라우터·링크 편집, JSON 입출력 | 서버 연동 |
| 링크 장애·복구 및 비용 변경 | OSPF 이벤트로 처리 |
| 독립 LSDB, LSA Flooding, 가상 시간, 라우터별 SPF, 재수렴·분할 | `backend/ospf/` 엔진 재사용 |
| 현재·과거 단계 Snapshot, Next/Play/Pause | 서버 이벤트와 연동 |
| `POST /api/route` | 기존 물리 토폴로지 Dijkstra 계산 유지 |
| Phase 3 분석 API | 재수렴, 물리 연결성·라우팅 일관성, 취약 링크, 단일 링크 복구 추천. [연동 계약](docs/api-contract.md#phase-3-분석-api) |
| 순차 복구 최적화 | 복구 예산 기반 정적 순위·동적 탐욕·완전 탐색 비교. Python 모듈과 CLI로 실행 (HTTP API·UI는 제안 단계, [복구 계획 문서](docs/analysis/recovery-planning.md)) |
| Kimi 진단 | 수동 웹 모드(관측 필터·프롬프트 복사·JSON 응답 검증·추가 조회·비교·결과 저장)와 Kimi Code 멤버십을 이용한 Method B/C 자동 수집 스크립트 |

시뮬레이션은 단일 영역 OSPF의 교육용 모델입니다. 실제 OSPF 패킷, LSA age/checksum, 인접성 협상은 구현하지 않습니다. 시작 시 각 연결 요소의 LSDB는 수렴한 상태입니다. 자세한 규칙은 [엔진 설명](docs/ospf/README.md), 엔드포인트와 데이터 구조는 [API 계약](docs/api-contract.md)을 보세요.

## 검증 빠른 가이드

아래 [설치](#설치)를 마친 뒤 저장소 루트에서 실행합니다. **API Key 없이** 모두 실행되며, 오른쪽은 2026-12-21 기준 새로 clone한 저장소에서 확인한 결과입니다 (Windows·Python 3.13, Ubuntu·Python 3.14).

| 확인 항목 | 명령 | 예상 결과 |
| --- | --- | --- |
| 전체 자동화 테스트 | `python -m pytest -q` (또는 `pytest -q`) | `246 passed` (실패 0). 경고는 외부 라이브러리의 DeprecationWarning이며 개수는 Python 버전에 따라 다름 |
| 분석 계층 데모 | `python -m backend.analysis.demo` | 연결성·취약 링크·복구 우선순위 출력 (마지막 줄 `recover #1: BD ...`) |
| 순차 복구 300개 시나리오 비교 | `python -m backend.analysis.recovery_planning_demo` | 출력 JSON의 `matches_optimal_score`가 정적 순위 **249**, 동적 탐욕 **282**, 완전 탐색 **300** |
| 독립 QA 재실행 | `python -m scripts.replay_phase3_qa_scenarios --output-dir <임시 폴더>` | `P3-QA-01`~`P3-QA-08` 8개 시나리오, 총 40개 체크포인트 저장 |
| Kimi 자동 수집 (키 없음) | `python -m scripts.run_kimi_agent_evaluation --check` | `Configuration error: KIMI_CODE_API_KEY is not set` 후 종료 코드 2 (정상 동작) |
| 웹 UI | 아래 [실행](#실행)의 서버 두 개 → `http://127.0.0.1:5500/frontend/` | 우측 상단 서버 연결 표시, 링크 장애 후 점선 표시·재수렴 로그·분석 탭·진단 요청 생성 |

PowerShell에서는 `python -m backend.analysis.recovery_planning_demo | Select-String matches_optimal_score`, macOS/Linux에서는 `| grep matches_optimal_score`로 벤치마크 수치만 볼 수 있습니다. QA 재실행 출력 폴더는 저장소 밖(예: `$env:TEMP\qa_replay`, `/tmp/qa_replay`)을 지정하면 작업 트리가 바뀌지 않습니다.

**API Key가 필요한 부분:** 실제 Kimi 호출은 팀의 Kimi Code 멤버십 키와 Claude Code CLI가 있어야 재현됩니다. 키 없이 확인할 수 있는 것은 (1) 가짜 에이전트로 전체 수집 흐름을 검사하는 `tests/test_kimi_agent_eval.py`, (2) 2026-12-20에 수집한 **실제 Kimi 응답 원본**(`data/experiments/kimi_agent_runs/`의 `records.json`·`summary.json`), (3) 그 결과와 한계를 정리한 [Kimi 자동 진단 실험 결과](docs/diagnosis/kimi-agent-results.md)입니다. 수동 웹 방식으로 수집한 실제 Kimi 응답과 Mock 결과는 실험 수치에 포함하지 않았습니다.

## 설치

Python 3.10 이상이 필요합니다.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

macOS/Linux에서는 `source .venv/bin/activate`로 활성화합니다.

## 실행

저장소 루트에서 터미널 두 개를 사용합니다.

```powershell
python -m uvicorn backend.main:app --reload
```

```powershell
python -m http.server 5500
```

브라우저에서 `http://127.0.0.1:5500/frontend/`를 엽니다. `index.html`을 더블클릭해 `file://`로 열면 API에 연결되지 않으므로 반드시 위 정적 서버 주소로 엽니다. API 문서는 `http://127.0.0.1:8000/docs`입니다. 로컬 프론트엔드는 같은 호스트의 8000 포트 API를 사용합니다. 다른 환경에서는 `frontend/api-adapter.js`보다 먼저 `window.ROUTE_LAB_API_BASE_URL`을 설정하거나 프론트와 API를 같은 origin에서 제공합니다. 추가 CORS origin은 `ROUTE_LAB_CORS_ORIGINS`에 쉼표로 구분해 지정합니다.

초기화의 차이: UI의 **Reset**은 현재 선택한 토폴로지의 실행을 초기화하고, **Basic topology**는 기본 4개 토폴로지를 선택합니다. 기존 `POST /api/reset`은 호환성을 위해 항상 기본 4개 네트워크로 돌아갑니다. 라우터·링크 구조 변경 및 JSON import는 새 실행을 시작하므로 이전 이벤트가 지워집니다.

## Kimi 수동 진단

Kimi 일반 웹 서비스 구독권을 사용합니다. **이 수동 모드에는 API Key, Kimi API 호출, 브라우저 자동 입력이 없습니다** (자동 수집은 아래 별도 절 참고). 웹 UI에서 링크 장애 등을 발생시킨 뒤 **관측 수준 1/2/3**을 고르고 **진단 요청 생성**을 누릅니다. 생성된 프롬프트는 그 시점의 서버 관측 정보를 고정합니다. **프롬프트 복사 → [Kimi 웹사이트](https://www.kimi.com/)에 직접 입력 → JSON 응답을 시뮬레이터에 붙여넣기 → 검증 및 비교** 순서로 진행합니다. Kimi가 추가 정보를 요청하면 JSON을 추가 관측 입력 칸에 넣어 허용된 정보를 추출하고, **추가 정보 복사**로 같은 Kimi 대화에 전달합니다.

Method A는 같은 최초 관측치만 쓰는 규칙 진단, Method B는 최초 관측치를 받은 Kimi 수동 응답, Method C는 추가 관측치를 받은 Kimi 수동 응답입니다. B를 먼저 제출하고 추가 조회 후 C를 제출합니다. 응답 출처는 **Kimi 웹 수동**과 **Mock 개발 테스트 전용**으로 구분됩니다. Mock 결과는 실제 Kimi 연구 결과로 취급하지 않습니다. 제출 결과는 Git에서 제외된 로컬 SQLite에 저장되고 JSON/CSV로 내려받을 수 있습니다. 수동 웹 방식으로 수집한 실제 Kimi 응답은 아직 없습니다. 자동 수집으로 얻은 실제 Kimi 결과는 아래 [Kimi 자동 수집](#kimi-자동-수집-kimi-code-멤버십) 절을 보세요. 자세한 절차·지표는 [진단 실험 가이드](docs/diagnosis-evaluation.md)와 [ROLE 4 보고서](docs/progress/PHASE2_ROLE4_REPORT.md)에 있습니다.

## Kimi 자동 수집 (Kimi Code 멤버십)

수동 웹 방식과 같은 블라인드 프롬프트·검증·평가 코드를 사용해 Method B/C 응답을 자동으로 수집합니다. Kimi Code 멤버십 키는 코딩 에이전트용이므로 백엔드가 Kimi를 직접 호출하지 않고, Kimi가 안내하는 방식대로 **Claude Code CLI를 Kimi Code 엔드포인트에 연결**해 호출합니다. 각 호출은 빈 임시 폴더에서 도구·MCP·설정 파일을 모두 끈 상태로 실행되어 저장소나 정답에 접근할 수 없습니다.

```powershell
npm install -g @anthropic-ai/claude-code
Copy-Item .env.example .env   # .env에 KIMI_CODE_API_KEY를 직접 입력 (Git 제외)
python -m scripts.run_kimi_agent_evaluation --check
python -m scripts.run_kimi_agent_evaluation
```

결과는 `data/experiments/kimi_agent_runs/<UTC 시각>/`의 `summary.json`, `records.json`, `run_log.json`에 저장되며 출처는 `kimi_code_agent`로 수동(`manual_web_unverified`)·Mock(`mock_test`)과 분리 집계됩니다. 키는 출력·결과에 기록하지 않습니다. 2026-12-20 실행 결과(10개 사례, 프롬프트 v2)는 [Kimi 자동 진단 실험 결과](docs/diagnosis/kimi-agent-results.md)에 정리했습니다. 사용 범위와 한계는 [진단 실험 가이드](docs/diagnosis-evaluation.md#kimi-code-에이전트-자동-수집)를 보세요.

## 테스트

```powershell
python -m pytest -q
node --check frontend/app.js
node --check frontend/phase2.js
node --check frontend/diagnosis.js
```

브라우저 점검 결과는 [UI 테스트 기록](docs/ui-test.md)에 있습니다. 엔진만 실행해 보려면 `python -m backend.ospf.demo`를 사용합니다.

재수렴 성능 지표, 연결성, 핵심 링크와 복구 우선순위 분석은 [분석 계층 문서](docs/analysis/README.md)에 있습니다. `python -m backend.analysis.demo`로 실행해 볼 수 있습니다. 예산이 있는 다단계 복구 계획(정적 순위, 동적 탐욕, 완전 탐색) 비교는 [복구 계획 문서](docs/analysis/recovery-planning.md)를 보고 `python -m backend.analysis.recovery_planning_demo`로 실행합니다.

독립 QA의 8개 시나리오는 `python -m scripts.replay_phase3_qa_scenarios --output-dir <출력 폴더>`로 재생합니다. 재생 JSON에는 장애를 드러내는 정보가 있어 QA와 운영자 검증에 사용합니다. 실제 LLM 블라인드 평가의 모델 입력은 기존 진단 관측 필터에서 생성합니다. [QA 재현 및 입력 범위](docs/qa/PHASE3_FINAL_QA_REPORT.md#실제-시뮬레이터-재생)

## LLM 활용

LLM은 두 가지로 썼습니다. **연구 대상**으로는 Kimi에게 네트워크 장애 진단을 맡겨 규칙 기반 진단과 비교했습니다. **개발 도구**로는 Codex와 Claude Code를 코딩 보조로 썼습니다. 개발용 LLM은 실험 결과를 만들거나 고치지 않았고, LLM이 쓴 코드는 테스트와 실제 실행으로 확인한 뒤 반영했습니다. 도구별 사용 내용, 사람이 결정한 것과 LLM이 한 것의 구분, 지킨 원칙은 [LLM 활용 정리](docs/LLM_USAGE.md)에 있습니다.

## 구성과 팀 기여

팀 역할 기록: ROLE 1은 백엔드·API·통합, ROLE 2는 Dijkstra와 OSPF 엔진, ROLE 3은 브라우저 UI·시각화, ROLE 4는 수동 Kimi 진단·비교 평가를 담당합니다. 역할별 구현·검증 경위는 아래 보고서에 보존했습니다.

| 경로 | 역할 |
| --- | --- |
| `backend/ospf/` | ROLE 2의 OSPF 유사 이벤트 엔진 |
| `backend/routing/` | 기존 Dijkstra와 라우팅 표 계산 |
| `backend/simulation/service.py` | ROLE 1의 단일 상태·REST 직렬화 계층 |
| `backend/main.py` | FastAPI 라우트 |
| `backend/diagnosis/` | ROLE 4의 관측 필터·세션·프롬프트·규칙 진단·검증·평가 저장 |
| `frontend/` | ROLE 3 UI와 ROLE 1의 실제 API 연동 |
| `data/topologies/` | ROLE 2가 제공한 4/8/12개 JSON |
| `tests/` | 알고리즘, API, 엔진 및 통합 테스트 |

기존 팀원 구현 및 인계 내용은 [ROLE 2 보고서](docs/progress/PHASE2_ROLE2_REPORT.md), [ROLE 3 보고서](docs/progress/PHASE2_ROLE3_REPORT.md)에 남아 있습니다. ROLE 1 통합 설계와 검증은 [ROLE 1 보고서](docs/progress/PHASE2_ROLE1_REPORT.md)를 보세요. ROLE 4는 ROLE 1의 시뮬레이션 상태와 기존 `window.renderKimiDiagnosis(payload)` 표시 함수를 재사용합니다.
