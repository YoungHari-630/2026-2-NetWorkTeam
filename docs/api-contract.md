# Phase 2 REST API 계약

FastAPI 기본 주소는 `http://127.0.0.1:8000`이며, 대화형 명세는 `/docs`에서 확인할 수 있다. 모든 요청과 응답은 JSON이다. 상태는 서버 프로세스 안의 **한 개 공유 시뮬레이션**에 보관되며, 재시작하면 기본 토폴로지로 돌아간다. 여러 작업자가 독립적으로 실험할 세션 API는 아직 없다.

## 토폴로지와 두 종류의 경로

```json
{"routers":[{"id":"A"},{"id":"B"}],"links":[{"id":"AB","source":"A","target":"B","cost":1,"active":true}]}
```

ID는 대소문자를 구분하는 비어 있지 않은 고유 문자열이다. 링크는 양방향이며 비용은 양의 정수다. 중복 ID, 존재하지 않는 끝점, 자기 링크, 잘못된 비용·상태는 거부한다. 연결되지 않은 그래프는 허용한다. 편집을 위한 정확한 `{"routers":[],"links":[]}`는 저장 가능하지만 OSPF 실행은 `409`로 거부된다.

`POST /api/route`는 **현재 물리 링크**에 대한 기존 전역 Dijkstra 결과다. `GET /api/routers/{router_id}/routes`는 해당 라우터의 **현재 LSDB를 이용해 마지막으로 실행한 SPF 결과**다. 장애 후 전파 중에는 두 결과가 다를 수 있다.

## 엔드포인트

| Method | Path | 요청 | 응답 및 의미 |
| --- | --- | --- | --- |
| GET | `/api/topology` | — | 현재 물리 토폴로지 |
| GET | `/api/topologies` | — | `{"presets":[{"name","router_count","link_count"}],"selected":"basic"}`; 이름 `basic`, `ring8`, `mesh12` |
| POST | `/api/topology/select` | `{"preset":"ring8"}` | 선택한 preset의 새 실행 Snapshot |
| PUT | `/api/topology` | 전체 토폴로지 JSON | 검증 후 `custom` 실행 시작, 현재 토폴로지 반환 |
| POST | `/api/links/toggle` | `{"link_id":"BD"}` | 링크 상태 반전, 물리 이벤트 한 개 즉시 처리, 토폴로지 반환 |
| POST | `/api/links/cost` | `{"link_id":"BD","cost":4}` | 비용 이벤트 한 개 즉시 처리, Snapshot 반환 |
| POST | `/api/route` | `{"source":"A","destination":"D"}` | 물리 토폴로지 Dijkstra `{source,destination,path,total_cost,reachable}` |
| GET | `/api/routers/{router_id}/routes` | — | `{router_id,step,lsdb_version,entries:[{destination,next_hop,total_cost,path,reachable}]}` |
| GET | `/api/routers/{router_id}/lsdb` | — | 엔진의 라우터별 LSDB 직렬화 `{router_id,version,lsas:[...]}` |
| GET | `/api/simulation/snapshot?step=N` | 선택적 0 이상 단계 번호 | 현재 또는 처리된 N번째 큐 이벤트 직후의 전체 상태 |
| GET | `/api/simulation/history` | — | `{events:[...],step,time}`; 실제 OSPF 기록 |
| POST | `/api/simulation/start` | `{"link_id":"BD","action":"fail"}`; action은 `fail`, `recover`, `toggle` | 첫 물리 이벤트 처리 후 Snapshot |
| POST | `/api/simulation/step` | — | `{processed:{event,records},snapshot}`; 대기열이 비면 `processed:null` |
| POST | `/api/simulation/run` | — | `{processed_events,snapshot}`; 대기열이 빌 때까지 처리 |
| POST | `/api/simulation/reset` | — | 현재 선택한 토폴로지의 최초 상태로 재시작한 Snapshot |
| GET | `/api/simulation/convergence` | — | 엔진의 `converged`, `status`, `reasons` 등 재수렴 판정 |
| GET | `/api/simulation/partition` | — | 엔진의 `partitioned`, `component_count`, `components`, `isolated_routers` |
| GET | `/api/simulation/observations` | — | ROLE 4용 읽기 전용 관측치; 물리 토폴로지와 장애 정답은 제외 |
| GET | `/api/simulation/events` | — | **기존 호환 API**: 링크 장애·복구만 `{events:[{event_id,step,event_type,router_id,source,destination,related_link,previous_state,new_state,description}]}` |
| POST | `/api/reset` | — | **기존 호환 API**: 언제나 기본 4개 토폴로지로 돌아가며 이벤트를 지움 |

`PUT /api/topology`는 라우터·링크의 구조 편집 및 JSON import에 사용한다. 이 작업과 preset 선택은 이전 실행의 기록·Snapshot을 지운다. 링크 장애·복구와 비용 변경은 기존 실행 안에서 프로토콜 이벤트로 처리한다. UI의 JSON export는 `GET /api/topology`로 받은 구조를 브라우저에서 파일로 저장한다.

## 직렬화와 시간

`POST /api/route`와 라우터별 경로 응답은 `total_cost`를 사용한다. 엔진 내부의 경로 항목은 `cost`를 쓰며 REST 계층에서만 변환한다. 도달 불가 경로는 `reachable:false`, `path:[]`, `total_cost:null`이다.

`/api/simulation/history`의 `record_id`는 **엔진 기록 한 건**의 ID다. 한 큐 이벤트에서 LSA 생성·전송·LSDB 갱신 등 여러 기록이 나올 수 있다. `step`은 처리된 **큐 이벤트 수**, `time`은 **가상 시간**이다. 둘은 같지 않다. 화면의 Play 간격은 실제 브라우저 타이머이며 가상 시간과 무관하다. 기록에는 엔진의 `event_type`, `router_id`, `caused_by`, `description`, `details`를 보존하고 REST 어댑터가 `step`, `related_link`, `origin_router_id`를 더한다. 기존 `/api/simulation/events`의 `link_failed`/`link_restored`는 별도 호환 구조이며 OSPF 이력을 대체하지 않는다.

Snapshot은 `time`, `topology`, `lsdbs`, `routing_tables`, `pending_events`, `event_history`, `convergence`, `partition`와 REST 어댑터의 `step`, `preset`, `simulation_ready`를 포함한다. LSDB와 Snapshot은 복사본이므로 응답 수정이 엔진에 영향을 주지 않는다. `step=0`은 해당 토폴로지 실행의 시작 상태다. 이력 저장은 프로세스 메모리를 사용한다.

## 오류와 연결

`404`: 알 수 없는 라우터·링크·Snapshot 단계. `409`: 빈 편집 화면에서 실행하거나 엔진이 거부한 상태 전이. `422`: 요청 형식·토폴로지 검증 실패. 오류 JSON은 FastAPI의 `detail` 필드를 사용한다. 프론트는 네트워크 오류와 HTTP 오류를 표시하며 실제 서버 모드에서 가상 경로를 성공 결과처럼 표시하지 않는다.

로컬 개발에서는 `localhost`와 `127.0.0.1`의 모든 포트를 CORS로 허용한다. 추가 origin은 서버 시작 전 `ROUTE_LAB_CORS_ORIGINS`에 쉼표로 구분해 설정한다. 프론트는 로컬 호스트에서 같은 호스트의 8000 포트를 기본 API로 쓰며, 다른 배포에서는 `window.ROUTE_LAB_API_BASE_URL`을 먼저 설정할 수 있다.

이 API는 단일 영역 OSPF를 이해하기 위한 이벤트 모델을 제공한다. 실제 OSPF 패킷, LSA age/checksum, 인접성 협상은 제공하지 않는다. 엔진의 정확한 가정은 [OSPF 설명](ospf/README.md)과 [공개 인터페이스](ospf/public-interface.md)에 있다.
