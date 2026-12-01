# Phase 2 통합 아키텍처

```text
브라우저 (frontend/app.js + phase2.js + diagnosis.js, Cytoscape.js)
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

ROLE 4 경로는 `SimulationService.diagnosis_capture()`가 하나의 잠금 안에서 실행 ID·현재 Snapshot·초기 기준 상태를 복사하는 데서 시작한다. `backend/diagnosis/observation.py`가 이 비공개 자료에서 관측 수준별 허용 필드만 생성한다. 진단 세션은 메모리에서 고정된 원본과 프롬프트를 유지한다. 추가 조회는 현재 UI 상태가 아니라 그 고정본을 읽는다. `rule_based.py`는 Kimi Method B와 동일한 최초 관측치를 사용한다. 물리 장애 정답은 `evaluation.py`에서만 사용하며 프롬프트·추가 조회에는 포함되지 않는다.

`diagnosis.js`는 수동 복사·붙여넣기 흐름과 기존 `window.renderKimiDiagnosis` 표시 함수를 연결한다. Mock 테스트 입력은 `mock_test`, 사용자가 Kimi 웹 응답이라고 표시한 입력은 `manual_web_unverified`로 별도 기록한다. 실제 Kimi 출처는 프로그램이 인증할 수 없다. 실험 기록은 Git에서 제외된 `data/experiments/role4.sqlite3`에 보관한다. 세션은 서버 재시작 시 사라지지만, 완료된 실험은 전체 내보내기 API로 복구 가능하다. Kimi API Provider, 자동 호출, Tool Calling은 구현 범위 밖이다.

`OSPFSimulator`가 현재 물리 링크와 프로토콜 상태의 단일 기준이다. 기존 `LinkManager`는 파일과 직접 테스트 호환성을 위해 남겨 두었으나 FastAPI 요청 처리에는 사용하지 않는다. 따라서 링크 토글을 별도 상태 관리기에 다시 적용하지 않는다. `SimulationService`는 단일 `RLock` 안에서 엔진의 상태 변이, 이벤트 처리, 응답용 직렬화를 수행한다. 응답용 이력과 시점별 Snapshot은 방어 복사한다.

기존 `POST /api/links/toggle` 계약은 호출 직후 링크 상태가 바뀌어야 한다. 엔진의 `toggle_link()`는 이벤트 예약만 하므로 서비스는 예약 직후 **한 큐 이벤트**를 처리한다. 이후의 감지, LSA 생성·Flooding, SPF, 재수렴은 대기열에 남아 `POST /api/simulation/step` 또는 `/run`으로 처리한다. `POST /api/links/cost` 및 `/api/simulation/start`도 같은 규칙이다. 기존 `/api/simulation/events`는 물리 링크 장애·복구만 기록하는 호환 어댑터이고, 실제 OSPF 이력은 `/api/simulation/history`에서 읽는다.

4/8/12개 preset은 `data/topologies/basic.json`, `ring8.json`, `mesh12.json`을 그대로 로드한다. `PUT /api/topology`는 라우터·링크 추가·삭제와 JSON import에 사용한다. 구조 변경이나 preset 선택은 새 `OSPFSimulator`를 만들고 이전 큐·이력·Snapshot을 지운다. 이는 이미 발생한 이벤트를 다른 그래프에 재적용하지 않기 위한 선택이다. 비용 변경과 장애·복구는 구조 변경 없이 현재 실행 안에서 OSPF 이벤트로 처리한다. 빈 편집 화면은 저장할 수 있으나 이벤트 실행은 차단한다.

프론트는 전체 토폴로지 및 편집을 서버 API에 저장한다. `mock-adapter.js`의 복사·입력 검증 유틸리티만 사용하며 경로·LSDB·OSPF 이벤트의 모의 데이터를 표시하지 않는다. 라우터별 라우팅 표는 `GET /api/routers/{id}/routes`, LSDB는 `GET /api/routers/{id}/lsdb`를 직접 읽는다. Next는 한 큐 이벤트를 처리하고, Play는 실제 Next를 브라우저 타이머로 반복하며, Pause는 타이머를 멈춘다. 이벤트 이력의 `step`, 엔진의 가상 `time`, Play 속도는 서로 다른 값이다. 화면 강조는 처리한 엔진 기록의 라우터·링크에 연결한다.

기존 `/api/route`는 물리 토폴로지의 중앙 Dijkstra로 유지한다. 따라서 전파 도중 라우터별 OSPF 표와 다를 수 있다. REST 어댑터는 엔진 표의 `cost`를 `total_cost`로 바꾼다. 자세한 응답 형식은 [API 계약](api-contract.md)에 있다.

기존 `GET /api/simulation/observations`는 원본 엔진 관측용으로 유지한다. 여기에 들어 있는 설명·LSA 상태 등이 실험 정답을 과도하게 드러낼 수 있으므로 ROLE 4 프롬프트의 직접 입력으로 쓰지 않는다. ROLE 4는 별도의 허용 목록 필터를 적용한다. 전체 Snapshot·물리 토폴로지는 평가 정답 생성에만 쓰인다.

## 운영 범위

현재 상태는 프로세스 메모리의 한 공유 시뮬레이션이다. 서버 재시작 또는 reload는 상태를 지우며, 다중 프로세스·사용자별 격리·영구 저장은 제공하지 않는다. 모든 처리 단계의 Snapshot을 메모리에 저장하므로 긴 실행은 메모리 사용이 늘 수 있다. 엔진은 교육용 단일 영역 OSPF 모델이며 실제 OSPF의 패킷 교환·LSA age/checksum·인접성 협상은 다루지 않는다.
