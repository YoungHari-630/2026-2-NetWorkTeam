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
| Kimi 진단 | ROLE 4용 UI 표시 인터페이스만 보존; 진단 로직 없음 |

시뮬레이션은 단일 영역 OSPF의 교육용 모델입니다. 실제 OSPF 패킷, LSA age/checksum, 인접성 협상은 구현하지 않습니다. 시작 시 각 연결 요소의 LSDB는 수렴한 상태입니다. 자세한 규칙은 [엔진 설명](docs/ospf/README.md), 엔드포인트와 데이터 구조는 [API 계약](docs/api-contract.md)을 보세요.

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

브라우저에서 `http://127.0.0.1:5500/frontend/`를 엽니다. API 문서는 `http://127.0.0.1:8000/docs`입니다. 로컬 프론트엔드는 같은 호스트의 8000 포트 API를 사용합니다. 다른 환경에서는 `frontend/api-adapter.js`보다 먼저 `window.ROUTE_LAB_API_BASE_URL`을 설정하거나 프론트와 API를 같은 origin에서 제공합니다. 추가 CORS origin은 `ROUTE_LAB_CORS_ORIGINS`에 쉼표로 구분해 지정합니다.

초기화의 차이: UI의 **Reset**은 현재 선택한 토폴로지의 실행을 초기화하고, **Basic topology**는 기본 4개 토폴로지를 선택합니다. 기존 `POST /api/reset`은 호환성을 위해 항상 기본 4개 네트워크로 돌아갑니다. 라우터·링크 구조 변경 및 JSON import는 새 실행을 시작하므로 이전 이벤트가 지워집니다.

## 테스트

```powershell
python -m pytest -q
node --check frontend/app.js
node --check frontend/phase2.js
```

브라우저 점검 결과는 [UI 테스트 기록](docs/ui-test.md)에 있습니다. 엔진만 실행해 보려면 `python -m backend.ospf.demo`를 사용합니다.

## 구성과 팀 기여

팀 역할 기록: ROLE 1은 백엔드·API·통합, ROLE 2는 Dijkstra와 OSPF 엔진, ROLE 3은 브라우저 UI·시각화, ROLE 4는 향후 장애 진단을 담당합니다. 역할별 구현·검증 경위는 아래 보고서에 보존했습니다.

| 경로 | 역할 |
| --- | --- |
| `backend/ospf/` | ROLE 2의 OSPF 유사 이벤트 엔진 |
| `backend/routing/` | 기존 Dijkstra와 라우팅 표 계산 |
| `backend/simulation/service.py` | ROLE 1의 단일 상태·REST 직렬화 계층 |
| `backend/main.py` | FastAPI 라우트 |
| `frontend/` | ROLE 3 UI와 ROLE 1의 실제 API 연동 |
| `data/topologies/` | ROLE 2가 제공한 4/8/12개 JSON |
| `tests/` | 알고리즘, API, 엔진 및 통합 테스트 |

기존 팀원 구현 및 인계 내용은 [ROLE 2 보고서](docs/progress/PHASE2_ROLE2_REPORT.md), [ROLE 3 보고서](docs/progress/PHASE2_ROLE3_REPORT.md)에 남아 있습니다. ROLE 1 통합 설계와 검증은 [ROLE 1 보고서](docs/progress/PHASE2_ROLE1_REPORT.md)를 보세요. ROLE 4는 읽기 전용 관측 API와 기존 `window.renderKimiDiagnosis(payload)` 표시 함수를 활용할 수 있습니다.
