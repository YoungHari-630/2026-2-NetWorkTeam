# Frontend

ROLE 3의 HTML/CSS/Cytoscape.js 화면에 ROLE 1의 실제 FastAPI OSPF 연동을 추가했다. 기본 4개, ring8, mesh12, 사용자 정의 그래프 모두 서버에서 실행된다. 라우터·링크 추가/삭제와 JSON import는 전체 토폴로지를 `PUT /api/topology`로 저장한다. 비용 변경과 장애·복구는 현재 실행의 OSPF 이벤트가 된다. JSON export는 현재 서버 토폴로지를 파일로 내려받는다.

저장소 루트의 터미널 두 개에서 다음을 실행한다.

```powershell
python -m uvicorn backend.main:app --reload
python -m http.server 5500
```

브라우저에서 `http://127.0.0.1:5500/frontend/`를 연다. 로컬 호스트에서는 프론트가 같은 호스트의 8000 포트 API를 사용한다. 다른 배포에서는 `api-adapter.js` 로드 전에 `window.ROUTE_LAB_API_BASE_URL`을 설정하거나 같은 origin으로 API를 제공한다. 서버 CORS 추가 origin은 `ROUTE_LAB_CORS_ORIGINS`로 설정한다.

라우팅 표는 선택한 라우터의 실제 SPF 결과이며, LSDB 표는 그 라우터의 실제 LSA를 보여 준다. 링크 장애 뒤 Next는 실제 이벤트 큐를 한 번 처리하고 Play는 큐를 순차 처리한다. Pause는 다음 브라우저 타이머 실행을 중단한다. 화면의 가상 시간과 이벤트 단계는 서버 Snapshot에서 가져온다. 기존 경로 계산기는 별도의 물리 토폴로지 Dijkstra API를 사용한다.

`mock-adapter.js`는 구조 편집 시 복사·검증만 돕는다. 8/12/custom 그래프, 라우팅 표, LSDB, OSPF 재수렴의 모의 데이터 공급원으로 사용하지 않는다. API가 실패하면 연결 오류가 표시되며 가상 경로 결과로 대체하지 않는다. Kimi 패널의 `window.renderKimiDiagnosis(payload)`는 ROLE 4용 표시 함수이고 현재 진단 호출은 없다.

[API 계약](../docs/api-contract.md), [브라우저 검증 기록](../docs/ui-test.md), [ROLE 1 통합 보고서](../docs/progress/PHASE2_ROLE1_REPORT.md)를 참고한다. [기존 ROLE 3 API 인계 요청](../docs/frontend/phase2-api-needs.md)은 당시 상태의 기록으로 보존한다.
