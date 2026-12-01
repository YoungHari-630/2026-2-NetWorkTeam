# Phase 2 통합 아키텍처

```text
브라우저 (frontend/app.js + phase2.js, Cytoscape.js)
              │ JSON / HTTP
              ▼
FastAPI (backend/main.py)
              │
              ▼
SimulationService (backend/simulation/service.py, RLock, REST 직렬화)
              │
              ▼
ROLE 2 OSPFSimulator (backend/ospf/)
    ├─ 물리 토폴로지, 이벤트 큐, 가상 시간
    ├─ 라우터별 LSA/LSDB, SPF, 라우팅 테이블
    ├─ 재수렴·분할 판정과 Snapshot
    └─ backend/routing/ Dijkstra 재사용
```

`OSPFSimulator`가 현재 물리 링크와 프로토콜 상태의 단일 기준이다. 기존 `LinkManager`는 파일과 직접 테스트 호환성을 위해 남겨 두었으나 FastAPI 요청 처리에는 사용하지 않는다. 따라서 링크 토글을 별도 상태 관리기에 다시 적용하지 않는다. `SimulationService`는 단일 `RLock` 안에서 엔진의 상태 변이, 이벤트 처리, 응답용 직렬화를 수행한다. 응답용 이력과 시점별 Snapshot은 방어 복사한다.

기존 `POST /api/links/toggle` 계약은 호출 직후 링크 상태가 바뀌어야 한다. 엔진의 `toggle_link()`는 이벤트 예약만 하므로 서비스는 예약 직후 **한 큐 이벤트**를 처리한다. 이후의 감지, LSA 생성·Flooding, SPF, 재수렴은 대기열에 남아 `POST /api/simulation/step` 또는 `/run`으로 처리한다. `POST /api/links/cost` 및 `/api/simulation/start`도 같은 규칙이다. 기존 `/api/simulation/events`는 물리 링크 장애·복구만 기록하는 호환 어댑터이고, 실제 OSPF 이력은 `/api/simulation/history`에서 읽는다.

4/8/12개 preset은 `data/topologies/basic.json`, `ring8.json`, `mesh12.json`을 그대로 로드한다. `PUT /api/topology`는 라우터·링크 추가·삭제와 JSON import에 사용한다. 구조 변경이나 preset 선택은 새 `OSPFSimulator`를 만들고 이전 큐·이력·Snapshot을 지운다. 이는 이미 발생한 이벤트를 다른 그래프에 재적용하지 않기 위한 선택이다. 비용 변경과 장애·복구는 구조 변경 없이 현재 실행 안에서 OSPF 이벤트로 처리한다. 빈 편집 화면은 저장할 수 있으나 이벤트 실행은 차단한다.

프론트는 전체 토폴로지 및 편집을 서버 API에 저장한다. `mock-adapter.js`의 복사·입력 검증 유틸리티만 사용하며 경로·LSDB·OSPF 이벤트의 모의 데이터를 표시하지 않는다. 라우터별 라우팅 표는 `GET /api/routers/{id}/routes`, LSDB는 `GET /api/routers/{id}/lsdb`를 직접 읽는다. Next는 한 큐 이벤트를 처리하고, Play는 실제 Next를 브라우저 타이머로 반복하며, Pause는 타이머를 멈춘다. 이벤트 이력의 `step`, 엔진의 가상 `time`, Play 속도는 서로 다른 값이다. 화면 강조는 처리한 엔진 기록의 라우터·링크에 연결한다.

기존 `/api/route`는 물리 토폴로지의 중앙 Dijkstra로 유지한다. 따라서 전파 도중 라우터별 OSPF 표와 다를 수 있다. REST 어댑터는 엔진 표의 `cost`를 `total_cost`로 바꾼다. 자세한 응답 형식은 [API 계약](api-contract.md)에 있다.

ROLE 4에는 `GET /api/simulation/observations`가 물리 장애의 정답을 제외한 읽기 전용 LSDB, 표, 기록, 재수렴 및 분할 상태를 제공한다. 실험 제어자는 별도로 전체 Snapshot·토폴로지를 읽을 수 있다. 진단 결과 표시용 `window.renderKimiDiagnosis(payload)`는 기존 UI의 표시 인터페이스로 보존했다. 이 단계에서는 LLM 호출·진단·평가를 구현하지 않았다.

## 운영 범위

현재 상태는 프로세스 메모리의 한 공유 시뮬레이션이다. 서버 재시작 또는 reload는 상태를 지우며, 다중 프로세스·사용자별 격리·영구 저장은 제공하지 않는다. 모든 처리 단계의 Snapshot을 메모리에 저장하므로 긴 실행은 메모리 사용이 늘 수 있다. 엔진은 교육용 단일 영역 OSPF 모델이며 실제 OSPF의 패킷 교환·LSA age/checksum·인접성 협상은 다루지 않는다.
