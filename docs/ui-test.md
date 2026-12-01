# Role 3 browser verification

Run the frontend from the repository root using `python -m http.server 5500`
and the API with `python -m uvicorn backend.main:app --reload`. Open
`http://127.0.0.1:5500/frontend/`.

## Browser results

| Check | Result | Data source |
| --- | --- | --- |
| 4-router initial topology and route A → B → D, cost 2 | Pass | Live API |
| Per-router routing table, including next hop/full path | Pass | Live `/api/route` |
| Link AB failure and recovery; route changes while failed | Pass | Live toggle/route/events APIs |
| Event ordering and next-event playback | Pass | Live link event log |
| 8-router and 12-router graph/options/link counts | Pass (8/12 routers, 12/18 links) | Local mock presets |
| Custom topology, add 2 routers and a weighted link | Pass | Local mock adapter |
| Import starter topology JSON and export current topology JSON | Pass | Local file import/browser download |
| Korean/English switch | Pass | Browser UI |
| LSDB mock label and data separation note | Pass | Local projection; not OSPF state |
| Unsupported route for local mock topologies | Pass (explained in UI) | No route calculation fabricated |
| API unavailable state | Pass | Browser loaded while server was unavailable |
| Browser Console errors | None observed | Browser developer log |

The link failure test created two records (`link_failed`, `link_restored`); the
API reset endpoint was called afterward and the test events were cleared.
The 8/12-router and custom topology tests used only local mock data. No browser
test claimed LSA flooding, independent router LSDBs, or OSPF convergence; those
APIs do not exist yet. Back/seek is not offered because there are no snapshots.

The final UI screenshot was captured during browser verification in the Codex
task. Browser automation provided an inline capture; no image file was written
into `docs/screenshots/` in this environment.

## ROLE 1 실제 OSPF 통합 검증 — 2026-11-30~12-01

위 표와 설명은 ROLE 3 PR #5 당시의 기록이다. 아래 검증은 `feature/phase2-backend`의 FastAPI와 HTTP 정적 파일 서버를 켜고 실제 브라우저에서 수행했다. `mock-adapter.js`는 편집 입력 검증에만 사용되었으며 OSPF 표·LSDB·이벤트의 데이터 원천은 서버였다.

| 조작 및 관찰 | 결과 |
| --- | --- |
| 기본 4개 토폴로지에서 BD 장애 → Next → Play → 복구 → Play | 실제 LSA 생성/전송, B의 sequence 2와 A의 sequence 1 불일치, SPF, 재수렴, A→D 비용 `2→5→2` 확인 |
| ring8 선택, R2-R3 장애와 복구 | 서버의 8개 라우터·10개 링크 표시, 실제 OSPF 이벤트 및 수렴 확인 |
| mesh12 선택, SEL-SUW 장애와 복구 | 서버의 12개 라우터·16개 링크 표시, 서울 LSA sequence 증가와 실제 이벤트 확인 |
| Custom 빈 편집 화면 → X, Y 및 X-Y 비용 3 추가 | 서버 저장, 라우터 X의 SPF 표에서 Y 비용 3 확인 |
| Custom X-Y 장애 → 실행 → 복구 → 실행 | 분할/재연결 상태, 라우터별 LSDB, 비용 3의 경로 복원 확인 |
| Custom X-Y 비용 3→7 | 물리 비용이 먼저 7, 일시적으로 SPF 표 3, 이후 LSA/LSDB/SPF를 거쳐 표 7 및 수렴 확인 |
| JSON import/export | Custom 서버 토폴로지 JSON 다운로드를 확인하고 `basic.json`을 파일 선택으로 불러와 서버의 4개 라우터·4개 링크 및 SPF 표를 확인 |
| Play 중 Pause | ring8에서 R1-R2 장애 후 0.5× 재생을 `#3`, 대기 5개 시점에 멈췄고 1.8초 뒤에도 `#3` 유지 확인 |
| 한국어/영어 전환 | 제목·제어·상태·이벤트 유형·현재 안내 문구의 번역 확인. 엔진의 자유 형식 이력 설명은 영어로 남는다. |
| 서버 중단·복구 | API 중단 후 새로고침 시 `Example mode`·`Server unavailable` 표시, 계산/토글/편집/재생 비활성화, 표·LSDB에 연결 필요 문구 확인. 서버 복구 후 새로고침 시 Live API·실제 표·LSDB 복귀 |
| 브라우저 Console 오류 | 관찰된 `error` 로그 없음 |

Next는 실제 서버 이벤트 한 개를 처리한다. Play는 서버 단계를 반복하고 화면의 `t`는 가상 시간, `#`은 큐 이벤트 처리 횟수다. 과거 Snapshot은 API 자동화 테스트로 확인했고 UI에 되감기 제어는 없다.
