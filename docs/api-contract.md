# REST API 계약

FastAPI 기본 주소는 `http://127.0.0.1:8000`이며, 대화형 명세는 `/docs`에서 확인할 수 있다. 요청과 일반 응답은 JSON이며 실험 결과 내보내기는 CSV도 지원한다. 시뮬레이션 상태는 서버 프로세스 안의 **한 개 공유 시뮬레이션**에 보관되며, 재시작하면 기본 토폴로지로 돌아간다. ROLE 4의 진단 세션은 생성 시점을 고정하지만 사용자별 시뮬레이션을 새로 만들지는 않는다.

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

Snapshot은 `time`, `topology`, `lsdbs`, `routing_tables`, `pending_events`, `event_history`, `convergence`, `partition`과 REST 어댑터의 `run_id`, `step`, `preset`, `simulation_ready`를 포함한다. `run_id`는 불투명 문자열이고 `step`은 0 이상의 정수다. LSDB와 Snapshot은 복사본이므로 응답 수정이 엔진에 영향을 주지 않는다. `step=0`은 해당 토폴로지 실행의 시작 상태다. 이력 저장은 프로세스 메모리를 사용한다.

## 오류와 연결

`404`: 알 수 없는 라우터·링크·Snapshot 단계. `409`: 빈 편집 화면에서 실행하거나 엔진이 거부한 상태 전이. `422`: 요청 형식·토폴로지 검증 실패. 오류 JSON은 FastAPI의 `detail` 필드를 사용한다. 프론트는 네트워크 오류와 HTTP 오류를 표시하며 실제 서버 모드에서 가상 경로를 성공 결과처럼 표시하지 않는다.

로컬 개발에서는 `localhost`와 `127.0.0.1`의 모든 포트를 CORS로 허용한다. 추가 origin은 서버 시작 전 `ROUTE_LAB_CORS_ORIGINS`에 쉼표로 구분해 설정한다. 프론트는 로컬 호스트에서 같은 호스트의 8000 포트를 기본 API로 쓰며, 다른 배포에서는 `window.ROUTE_LAB_API_BASE_URL`을 먼저 설정할 수 있다.

이 API는 단일 영역 OSPF를 이해하기 위한 이벤트 모델을 제공한다. 실제 OSPF 패킷, LSA age/checksum, 인접성 협상은 제공하지 않는다. 엔진의 정확한 가정은 [OSPF 설명](ospf/README.md)과 [공개 인터페이스](ospf/public-interface.md)에 있다.

## Phase 3 분석 API

순차 복구 전략은 Python 분석 모듈과 CLI에서 실행할 수 있다. `GET /api/analysis/recovery-plan`의 제안 형식은 별도 명세에 있다. 현재 HTTP 분석 계약은 아래 네 경로를 제공한다. [순차 복구 실행 및 제안 계약](analysis/recovery-planning.md)

| Method | Endpoint | 요청 파라미터 | 성공 결과 |
| --- | --- | --- | --- |
| GET | `/api/analysis/reconvergence` | 없음 | 현재 실행의 OSPF 재수렴 에피소드와 통계 |
| GET | `/api/analysis/connectivity` | 없음 | 물리 연결성·분할 및 OSPF 라우팅 일관성 |
| GET | `/api/analysis/critical-links` | 없음 | 활성 링크를 하나씩 장애 처리한다고 가정한 영향도 |
| GET | `/api/analysis/recovery` | 없음 | 비활성 링크를 하나씩 복구한다고 가정한 개선 효과 |

네 API는 본문 없이 호출한다. 응답은 `200 application/json`이며, 각 결과 객체 최상위에 `run_id` 문자열과 `step` 정수가 있다. `data` 래퍼는 없다. 과거 단계 조회는 `GET /api/simulation/snapshot?step=N`에만 제공한다. [실제 응답 JSON](analysis/examples/06_analysis_api_responses.json)은 A–B–C에서 BC를 끊은 뒤 캡처한 네 API 응답 전체와 재수렴 완료 후의 응답을 담고 있다.

### 실행 식별자와 갱신 규칙

- 서버 초기 실행, 기본 또는 선택 토폴로지 Reset, 프리셋 재선택, 성공한 구조 편집과 JSON import는 새 `run_id`를 만들고 `step=0`부터 시작한다. 동일한 프리셋과 토폴로지로 돌아가도 새 ID가 발급된다. 기존 토폴로지 전용 응답의 형식은 유지한다.
- 링크 장애·복구·비용 변경과 시뮬레이션 진행은 같은 `run_id`를 유지한다. 큐 이벤트를 처리할 때마다 `step`이 1 증가한다. 대기열이 비어 있는 Step 호출은 `step`을 유지한다. 과거 Snapshot에는 같은 실행의 해당 단계가 기록되며 새 실행을 설치하면 이전 단계 이력이 지워진다. 기존 이력·토폴로지 전용 API의 키는 유지한다.
- 요청마다 잠금 안에서 한 Snapshot을 복사하고, 잠금을 해제한 뒤 복사본의 데이터와 `(run_id, step)`으로 결과를 만든다. 네 요청의 캡처 시점은 각각 다를 수 있다. 분석 도중 Step이나 Reset이 완료되어도 응답은 실제 계산에 사용한 식별자를 가진다. 분석 조회는 이벤트 처리, 링크 변경 또는 가상 시간 진행을 일으키지 않는다.
- ROLE 3 화면은 조회 전후에 현재 Snapshot을 확인하고, 화면에 반영할 각 분석 결과의 `run_id`와 `step`이 최신 Snapshot의 값과 **둘 다** 같은지 확인한다. 하나라도 잘못되거나 누락되면 해당 결과를 폐기한다. 토폴로지 변경과 리셋이 완료되면 대기 중인 조회도 무효화하고 같은 기준으로 다시 읽는다. Snapshot GET과 네 분석 GET 응답에는 `Cache-Control: no-store`가 포함된다.

### 재수렴 응답

| 최상위 필드 | 타입 | 의미 |
| --- | --- | --- |
| `time_unit` | 문자열 | 가상 시뮬레이션 시간 단위 |
| `episode_count`, `completed_episode_count` | 정수 | 전체·완료 에피소드 수 |
| `has_ongoing_episode` | 불리언 | 마지막 에피소드가 진행 중인지 여부 |
| `episodes` | 객체 배열 | 이벤트 기록 순서대로 산출한 에피소드 |
| `summary` | 객체 | 완료 에피소드의 `total_duration`, `average_duration`, `max_duration`, `min_duration` 각 숫자 또는 `null` |
| `matches_simulator_episodes` | 선택적 불리언 | 완료 에피소드 지표가 엔진 집계와 일치하는지 여부. 빈 토폴로지에서는 생략 |

| `episodes[]` 필드 | 타입 | 의미 |
| --- | --- | --- |
| `episode_id`, `start_record_id` | 정수 | 에피소드 번호 및 첫 엔진 기록 번호 |
| `end_record_id` | 정수 또는 `null` | 수렴을 확정한 엔진 기록 번호 |
| `status`, `convergence_status`, `complete` | 문자열, 문자열, 불리언 | 진행 중이면 `ongoing`, `converging`, `false`. 완료면 `completed`, `converged`, `true` |
| `time_unit`, `started_at`, `last_activity_time` | 문자열, 숫자, 숫자 | 가상 시간 단위, 시작 시각, 후속 기록을 포함한 마지막 관련 활동 시각 |
| `converged_at`, `duration`, `elapsed_so_far` | 각 숫자 또는 `null` | 완료 시 종료 시각·소요 시간이 채워지고 경과 시간은 `null`. 진행 중이면 종료 시각·소요 시간이 `null`이고 경과 시간이 채워짐 |
| `partitioned_at_convergence` | 불리언 또는 `null` | 완료 시 물리적 분할 여부. 진행 중이면 `null` |
| `current_partition` | 선택적 객체 | 진행 중인 마지막 에피소드에만 포함. `partitioned` 불리언, `component_count` 정수, `components` 문자열 배열의 배열, `isolated_routers` 문자열 배열 |
| `trigger_event_ids` | 문자열 배열 | 에피소드를 유발한 큐 이벤트 ID |
| `topology_changes` | 객체 배열 | `time` 숫자, `event_type` 문자열, `link_id` 문자열, `event_id` 문자열. 링크 장애·복구·비용 변경 기록 |
| `record_count`, `post_convergence_record_count` | 정수 | 에피소드 중·수렴 후 엔진 기록 수 |
| `lsa_generations`, `lsa_transmissions`, `lsa_receptions`, `lsa_rejections`, `lsa_drops` | 정수 | 생성·전송·수신·거부·손실 건수 |
| `lsa_rejections_by_reason` | 문자열 → 정수 객체 | 사유별 거부 건수 |
| `lsdb_updates`, `lsdb_updates_self_originated`, `lsdb_updates_from_flooding` | 정수 | 전체·직접 생성·전파로 인한 LSDB 갱신 횟수 |
| `spf_calculations`, `routing_table_update_records` | 정수 | SPF 실행 수 및 라우팅 표 변경 기록 수 |
| `routers_with_routing_table_changes`, `routers_with_net_routing_table_change` | 문자열 배열 | 중간 변경 또는 시작·종료 기준 순변경이 있는 라우터 ID |
| `routing_table_changed_router_count`, `net_routing_table_changed_router_count` | 정수 | 위 두 라우터 목록의 길이 |
| `post_convergence_counts` | 객체 | 수렴 후 `lsa_transmissions`, `lsa_receptions`, `lsa_rejections`, `lsa_drops` 각 정수 |

초기 또는 빈 토폴로지의 `episodes`는 `[]`, 집계 시간은 모두 `null`이다. 물리적으로 분할된 상태에서도 각 구성 요소에서 프로토콜이 수렴할 수 있다. 수렴 후 처리되는 이벤트는 `duration`에 더하지 않는다.

### 연결성 응답

| 최상위 필드 | 타입 | 의미 |
| --- | --- | --- |
| `router_count`, `active_link_count`, `inactive_link_count`, `component_count` | 정수 | 물리 토폴로지의 라우터·링크·연결 요소 수 |
| `components` | 객체 배열 | 각 요소는 `component_id` 정수, `size` 정수, `router_ids` 문자열 배열 |
| `partitioned` | 불리언 | 연결 요소가 둘 이상인지 여부 |
| `isolated_routers` | 문자열 배열 | 한 라우터로 구성된 요소의 라우터 ID |
| `total_pairs`, `reachable_pairs`, `unreachable_pairs` | 정수 | 서로 다른 라우터의 전체·도달 가능·도달 불가 비순서 쌍 수 |
| `connectivity_ratio` | 숫자 또는 `null` | `reachable_pairs / total_pairs`. 라우터가 둘 미만이면 `null` |
| `routing_consistency` | 객체 | 라우터별 OSPF 표와 물리 연결성의 차이 |

| `routing_consistency` 필드 | 타입 | 의미 |
| --- | --- | --- |
| `ordered_pairs_checked`, `physically_reachable_ordered_pairs`, `routed_ordered_pairs` | 정수 | 검사·물리적으로 도달 가능·OSPF 경로가 있는 출발지→목적지 순서 쌍 수 |
| `stale_route_count`, `missing_route_count`, `routes_over_inactive_links_count` | 정수 | 아래 세 목록의 길이 |
| `stale_routes`, `missing_routes` | 객체 배열 | 각 항목은 `source`, `destination` 문자열. 물리적 경로가 사라졌는데 표에 남아 있거나, 물리적으로 도달 가능하나 표에 경로가 없는 쌍 |
| `routes_over_inactive_links` | 객체 배열 | `source`, `destination` 문자열, `path` 문자열 배열, `inactive_hops` 문자열 2개짜리 배열의 배열 |
| `consistent` | 불리언 | 세 불일치 목록이 모두 비어 있는지 여부 |

빈 토폴로지에서 요소·불일치 목록은 `[]`, 개수는 `0`이다. `consistent:true`는 이 검사의 세 가지 불일치가 없다는 뜻이다. 물리 경로와 OSPF 경로의 전체 비용 일치까지 검증하는 값은 아니다.

### 취약 링크·복구 우선순위 응답

| 최상위 필드 | 취약 링크 | 복구 우선순위 |
| --- | --- | --- |
| `analysis` | 문자열 `critical_links` | 문자열 `recovery_priority` |
| 토폴로지 기준 객체 | `baseline` | `current` |
| `candidate_count`, `candidates` | 정수, 활성 링크 후보 객체 배열 | 정수, 비활성 링크 후보 객체 배열 |
| 최상위 후보 | `most_critical_link` 문자열 또는 `null`. 활성 링크가 없으면 `null` | `recommended_link` 문자열 또는 `null`. 후보가 없거나 모두 0점이면 `null` |
| `ranking_rule` | 문자열. 새 도달 불가 쌍, 비용 증가 합 순으로 내림차순, 링크 ID 오름차순 | 문자열. 새 도달 가능 쌍, 비용 감소 합 순으로 내림차순, 링크 ID 오름차순 |
| 해석 범위 | `scope` 문자열 | `limitations` 문자열 배열 |

`baseline`과 `current`에는 연결성 응답의 `router_count`, `active_link_count`, `inactive_link_count`, `component_count`, `components`, `partitioned`, `total_pairs`, `reachable_pairs`, `unreachable_pairs`, `connectivity_ratio`가 같은 타입으로 들어간다.

| 공통 후보 필드 | 타입 | 의미 |
| --- | --- | --- |
| `link_id`, `source_router`, `target_router` | 문자열 | 링크 ID와 양 끝 라우터 |
| `cost`, `resulting_component_count`, `comparable_pair_count` | 정수 | 양의 링크 비용, 가정 적용 후 연결 요소 수, 가정 전후 모두 도달 가능한 비순서 쌍 수 |
| `rank`, `impact_rank` | 정수 | ID로 동점을 정리한 순위와, 같은 효과가 공유하는 등수. 공동 등수는 `1, 2, 2, 4` 방식 |

| 취약 링크 후보 필드 | 복구 우선순위 후보 필드 | 타입 및 의미 |
| --- | --- | --- |
| `baseline_reachable_pairs`, `remaining_reachable_pairs` | `current_reachable_pairs`, `reachable_pairs_after_recovery` | 정수. 가정 전·후의 도달 가능 쌍 수 |
| `newly_unreachable_pairs`, `newly_unreachable_pair_list` | `newly_reachable_pairs`, `newly_reachable_pair_list` | 정수와 문자열 2개짜리 배열의 배열. 도달 가능 여부가 바뀐 비순서 쌍 수·목록 |
| `pairs_with_cost_increase`, `total_path_cost_increase` | `pairs_with_cost_reduction`, `total_path_cost_reduction` | 정수. 동일 비교 쌍 중 비용이 변한 쌍 수와 양의 변화량 합 |
| `average_path_cost_increase`, `max_path_cost_increase` | `average_path_cost_reduction`, `max_path_cost_reduction` | 평균은 숫자, 최대는 정수. 비교 쌍이 없으면 둘 다 `null`. 평균의 분모는 전체 비교 가능 쌍이며, 비교 쌍은 있고 변화가 없으면 최대는 `0` |
| `connectivity_ratio_after_failure` | `connectivity_ratio_after_recovery` | 가정 적용 후 연결성 비율. 숫자 또는 `null` |
| `disconnects_network` | `has_immediate_benefit` | 불리언. 새로 끊기는 쌍 존재 여부 또는 새로 연결되는 쌍·비용 감소 존재 여부 |

빈 후보는 `candidates:[]`이다. 복구 후보의 효과가 모두 0이면 후보 목록은 유지하고 추천만 `null`로 전달한다. 결과는 현재 상태, 고정된 양의 비용, 단일 링크 복구에 대한 한계 효과를 의미한다. 여러 링크를 순차 복구할 때 효과는 달라질 수 있으며 전체 최적 복구 순서를 계산하지 않는다.

### PR #10 인계 및 오류 처리

- 네 경로와 PR에서 읽는 `episodes`, 연결성 필드, `candidates`와 순위·비용·연결성 비율, `limitations`의 이름은 그대로 맞춘다. 물리 연결성은 최상위에 있고 `routing_consistency`를 추가했다. 결과 렌더링은 PR의 기존 직접 응답 처리로 가능하다.

#### ROLE 3 수정 목록

1. **자동 재생 완료 후 갱신.** Chrome에서 기본 토폴로지의 `BD` 장애 → Play 자연 종료 → `BD` 복구를 실행하면 시뮬레이터는 step 18인데 대시보드는 step 1과 `stale`에 머무른다. 재생 상태와 분석 재조회 시점을 실제 Step·Play 종료, 리셋, 토폴로지 편집의 완료에 연결한다. [PR의 재조회 처리](https://github.com/YoungHari-630/2026-2-NetWorkTeam/blob/7068808fae688d428fc2ae74da91dfdc472906d2/frontend/analysis.js#L109-L120)
2. **비활성 복구 후보 강조.** `BD` 장애 후 복구 후보 행을 클릭해도 그래프에서 링크 색이 바뀌지 않는다. 복구 후보의 링크 자체는 비활성이므로, 상태를 바꾸지 않고 해당 그래프 요소를 강조한다. [PR의 링크 강조 처리](https://github.com/YoungHari-630/2026-2-NetWorkTeam/blob/7068808fae688d428fc2ae74da91dfdc472906d2/frontend/analysis.js#L40-L52)
3. **분석 응답의 식별자 검사.** 화면에 적용할 결과 각각의 `run_id`·`step`을 필수로 확인한다. 누락되거나 최신 Snapshot과 일치하지 않는 응답을 폐기한다. [PR의 응답 적용 처리](https://github.com/YoungHari-630/2026-2-NetWorkTeam/blob/7068808fae688d428fc2ae74da91dfdc472906d2/frontend/analysis.js#L95-L107)

#### 오류 처리

- 유효한 빈 토폴로지, 빈 후보, 진행 중인 수렴은 `200`으로 표시한다. 미지원 경로는 `404` (`{"detail":"Not Found"}`), 지원하지 않는 HTTP method는 `405`, 기존 Snapshot의 음수 단계는 `422`, 현재 실행에 보존되지 않은 단계는 `404`다. 분석 GET에는 사용자 입력 검증 파라미터가 없다. 예상 밖 서버 오류는 `500`이며 본문이 JSON이라는 보장은 없다. 네트워크 오류나 HTTP 실패는 조회 실패로 표시하고, 빈 결과로 표시하는 경우와 구분한다.

## ROLE 4 수동 진단 API

Kimi API 호출 엔드포인트는 없다. 자동 수집은 서버 API가 아니라 `scripts/run_kimi_agent_evaluation.py`에서 수행한다([진단 실험 가이드](diagnosis-evaluation.md#kimi-code-에이전트-자동-수집)). 모든 Kimi 입력·출력은 사용자가 웹사이트와 시뮬레이터 사이에서 직접 복사한다. `GET /api/simulation/observations`의 원본은 설명·LSA 세부 정보로 정답이 드러날 수 있으므로 프롬프트에 직접 넣지 않는다.

| Method | Path | 요청 | 응답 |
| --- | --- | --- | --- |
| GET | `/api/diagnosis/config` | — | `mode:"manual_web", api_enabled:false`, 추가 조회 상한 |
| POST | `/api/diagnosis/sessions` | `{"level":2}` (1·2·3) | opaque `session_id`, `simulation_run_id`, `step`, `time`, `prompt_version`, 고정된 `observation`, `prompt`, Method A `rule_result` |
| GET | `/api/diagnosis/sessions/{id}` | — | 고정된 관측·프롬프트와 규칙 결과; 물리 정답 제외 |
| POST | `/api/diagnosis/sessions/{id}/additional` | `{"requests":[{"kind":"lsdb","router_id":"A"}]}` | 고정 시점의 `additional_evidence`, 같은 Kimi 대화에 보낼 `followup_prompt`, 남은 조회 횟수 |
| POST | `/api/diagnosis/sessions/{id}/responses` | 아래 `ManualSubmission` | 원본·파싱 응답·평가·정답·Method A 평가 |
| GET | `/api/diagnosis/sessions/{id}/export?format=json|csv` | — | 해당 세션의 A/B/C 및 오류 기록; 수동 응답 제출 후 허용 |
| GET | `/api/diagnosis/sessions/{id}/summary` | — | 해당 세션의 출처별 지표·분모·오류 수 |
| GET | `/api/diagnosis/experiments/export?format=json|csv` | — | 수동 또는 Mock 응답이 제출된 세션의 전체 기록 |
| GET | `/api/diagnosis/experiments/summary` | — | 완료 세션의 방법·출처별 집계; 실제 Kimi와 Mock을 합치지 않음 |

`ManualSubmission` 예:

```json
{"method":"B","source":"manual_kimi","model_name":"웹 UI에 표시된 모델명","raw_response":"{...}","response_time_seconds":null,"total_time_seconds":null}
```

`source`는 `manual_kimi`(기본값), 개발 검증 전용 `mock_test`, 자동 수집 스크립트 전용 `kimi_code_agent`다. 저장 기록의 `provider_mode`는 각각 `manual_web_unverified`, `mock_test`, `kimi_code_agent`다. 프로그램은 사용자가 붙여넣은 문장의 실제 Kimi 출처를 인증할 수 없다. 시간을 입력하지 않으면 N/A로 저장하며 자동으로 추정하지 않는다. Method B는 추가 조회 전에, Method C는 추가 조회 후 제출한다. 한 세션에서 추가 조회는 **3회, 총 10개 요청**, 응답 제출은 오류 시도를 포함해 **4회**까지 허용한다. 한 요청 묶음은 최대 5개다.

표준 응답 JSON의 필수 필드는 `case_id`(진단 세션 ID), `diagnosis_status`(`FAULT_DETECTED`·`NO_FAULT`·`INSUFFICIENT_EVIDENCE`), `fault_type`, `suspected_router_ids`, `suspected_link_ids`, `alternative_hypotheses`, `evidence_references`, `explanation`, `uncertainty`, `missing_information`, `requested_observations`, `recommended_actions`다. `fault_type`은 `NO_FAULT`, `LINK_FAILURE`, `MULTIPLE_LINK_FAILURES`, `LINK_COST_CHANGE`, `LINK_RECOVERY`, `NETWORK_PARTITION`, `LSDB_INCONSISTENCY`, `UNKNOWN` 중 하나다. `INSUFFICIENT_EVIDENCE`는 `UNKNOWN`을 사용한다. `requested_observations` 항목은 `lsdb`, `routing_table`, `link_status`, `path_cost`, `reachability`, `recent_events`, `snapshot` 중 읽기 전용 종류와 필요한 ID만 허용한다.

잘못된 JSON·필수 필드 누락·상태 불일치·없는 라우터/링크/근거 ID·금지된 추가 조회는 `422`이며 `detail:{category,message}`를 반환한다. 가능한 분류는 `format_error`, `case_mismatch`, `hallucination`, `evidence_error`, `invalid_request`, `query_limit`, `method_error`, `submission_limit`, `state_error`, `not_ready`다. 파싱 실패 원본도 오류 상태로 저장한다. `404`는 없는 진단 세션이다. 저장된 실험은 `data/experiments/role4.sqlite3`에 남지만 진행 중 세션은 서버 재시작 시 사라진다.
