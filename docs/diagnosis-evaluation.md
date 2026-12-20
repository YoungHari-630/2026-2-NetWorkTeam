# ROLE 4 Kimi 진단·비교 실험 가이드 (수동 웹 + 자동 수집)

## 확정된 실행 방식

수동 웹 방식은 Kimi 일반 웹 서비스 구독권을 사용한다. 이 방식에는 자동 호출, Tool Calling, 웹 브라우저 우회 연동, 토큰/비용 측정이 없다. 유료 Open Platform 크레딧 없이 실제 응답을 자동 수집하는 경로는 아래 [Kimi Code 에이전트 자동 수집](#kimi-code-에이전트-자동-수집)에 별도로 정리했다. 프로그램은 관측치 추출, 프롬프트 작성, 응답 검증, 평가와 저장을 담당한다. **Kimi 웹사이트에 입력하고 응답을 가져오는 작업은 사용자가 수행한다.**

1. 백엔드와 프론트엔드를 실행하고 네트워크 장애·비용 변경 등을 발생시킨다. 재수렴 중 또는 완료 후 원하는 시점에 멈춘다.
2. 진단 패널에서 관측 수준(1 충분, 2 제한, 3 불완전)을 고르고 **진단 요청 생성**을 누른다. 서버는 실행 ID, 단계, 가상 시간, 관측치, 프롬프트 버전을 고정한다.
3. Method A 규칙 진단은 같은 최초 관측치로 즉시 계산된다. Method B를 위해 **프롬프트 복사** 후 [Kimi 웹사이트](https://www.kimi.com/)의 새 대화에 직접 입력한다. 프롬프트 파일 저장도 가능하다.
4. Kimi의 JSON 응답을 **Kimi JSON 응답** 칸에 붙여넣거나 파일로 불러온다. 실제 웹 UI에 표시된 모델명을 적고, 측정했다면 모델 응답 시간과 전체 수동 소요 시간을 각각 입력한다. 출처는 **Kimi 웹 · 수동**으로 둔다.
5. **검증 및 비교**를 누른다. 형식·ID·근거 참조가 유효하면 Method B, Method A, 물리 정답의 평가가 표시된다. 진단 링크·라우터가 그래프에서 강조된다. 자연어 근거의 의미적 타당성은 별도 사람이 검토한다.
6. 추가 정보가 필요한 경우 Kimi가 낸 `requested_observations`를 입력 칸에 붙여넣거나 전체 응답을 붙여넣고 **허용된 관측 정보 추출**을 누른다. 응답은 그 세션의 **고정 시점**에서만 생성된다. **추가 정보 복사**로 같은 Kimi 대화에 전달한다.
7. Kimi의 최종 JSON을 붙여넣고 Method C로 검증한다. **결과 JSON/CSV 저장** 버튼은 Method A/B/C와 오류 기록을 내려받는다. 전체 완료 실험은 `/api/diagnosis/experiments/export`로 내보낼 수 있다.

개발자가 만든 JSON은 반드시 **Mock · 개발 테스트 전용** 출처를 선택한다. Mock 데이터는 실제 Kimi 실험의 정확도·속도를 주장하는 데 쓰지 않는다. 수동 웹 방식으로 수집한 실제 Kimi 응답은 아직 없다. 자동 수집 결과는 [Kimi 자동 진단 실험 결과](diagnosis/kimi-agent-results.md)에 있다.

## 관측 정보 정책

ROLE 1의 `/api/simulation/observations`는 원본 기록과 LSA가 정답을 드러낼 수 있으므로 프롬프트 입력으로 직접 사용하지 않는다. 진단 세션 생성 시 읽은 전체 Snapshot·초기 토폴로지는 서버 내부에만 남는다. 프롬프트에는 라우터/링크 ID, 라우터가 계산한 경로, 제한 수준에 맞는 LSA 보고·프로토콜 기록을 허용 목록으로 다시 만든다. 물리 링크의 현재 `active` 상태, 제어 명령, 이벤트 설명·상세 정보, preset·시나리오명·개발 Case ID, 파일명은 넣지 않는다. 프롬프트의 `case_id`는 정답과 무관한 무작위 진단 세션 ID다.

| 수준 | 최초 제공 | 해석 |
| --- | --- | --- |
| 1 | 모든 라우터의 SPF 경로·초기 비교, 라우터 자신의 LSA가 보고한 링크 상태/비용, 관측된 LSA 상태 전이, 허용된 프로토콜 이벤트 유형 | 충분한 정보. LSA의 `reported_active`는 라우터의 지식이며 물리 정답이 아니다. 직접적인 상태 근거를 의도적으로 제공하는 수준이다. |
| 2 | 앞의 최대 두 라우터 경로·초기 비교, 위치를 제거한 최근 프로토콜 이벤트 유형 | 제한된 추론. 직접적인 링크 상태/위치는 없다. |
| 3 | 한 라우터의 초기/오래된 경로와 LSDB 버전; 개발 사례에는 검증되지 않은 사람의 신고를 명시적으로 추가할 수 있다 | 부족·상충 정보. 원인을 확정하기보다 조회 요청 또는 보류를 평가한다. |

초기 기준 경로도 라우터의 SPF 결과다. 추가 조회는 `lsdb`, `routing_table`, `link_status`, `path_cost`, `reachability`, `recent_events`, `snapshot`의 읽기 전용 값만 반환한다. 링크 상태는 현재 물리 상태가 아니라 고정된 라우터 LSA의 **보고**다. 이벤트는 종류/시간/라우터만 허용하며 설명·제어 기록은 제외한다. 세션 생성 뒤 사용자가 네트워크를 바꿔도 이전 세션의 추가 조회는 바뀌지 않는다. 추가 조회 3회·총 10개, 응답 제출 4회 상한을 적용한다.

## 진단 및 검증

규칙 진단기는 최초 관측치에서 두 끝점 LSA의 합치된 down 보고, 비용 변경, 복구 전이를 비교한다. 도달 불가 경로가 관측되면 분할을 판정할 수 있다. 끝점 보고가 충돌하거나 링크 위치가 보이지 않으면 `INSUFFICIENT_EVIDENCE`로 보류한다. 시뮬레이터의 물리 정답을 읽어 진단을 반환하지 않는다.

붙여넣은 응답은 Pydantic의 필수 필드·허용 상태·장애 유형·추가 조회 종류를 검사한다. 서버는 세션 ID, 실제 존재하는 라우터/링크, 전달된 근거 ID, 추가 조회 대상·상한을 검사하고 원문과 파싱 결과를 따로 저장한다. 없는 위치 ID는 `hallucination`, 없는 근거 ID는 `evidence_error`, JSON/필드 오류는 `format_error`, 유효한 형식이나 틀린 정답은 평가상 오진으로 구분한다. 참조한 근거 객체에 진단 링크가 직접 포함되는지도 자동 표기한다. **자연어 설명이 실제로 그 근거에서 따라오는지는 자동 확정하지 않으며 수동 검토 대상으로 남긴다.**

## 평가 지표와 분모

각 세션은 물리 정답(`ground_truth`)과 관측 수준에 따른 기대 상태(`expected_status_from_observations`)를 별도로 가진다. 부족한 정보에서는 적절한 보류가 정답이 될 수 있다. 아래의 N/A는 JSON `null`이며 집계 분모에서 제외한다. Method B는 A와 같은 최초 정보, Method C는 추가 정보 효과를 평가한다. A에 동일 추가 예산을 준 비교군은 현재 제공하지 않는다.

| 지표 | 계산·분모 |
| --- | --- |
| Fault Detection Accuracy | 판단 가능한 사례에서 `FAULT_DETECTED` 이진 판정의 일치 비율. 기대 상태가 정보 부족이면 N/A |
| Fault Type Accuracy | 판단 가능한 장애 및 복구 사례에서 유형 정확 일치 비율. 기타는 N/A |
| Fault Localization Accuracy | 판단 가능한 장애 사례에서 링크 ID 집합의 정확 일치 비율 |
| Precision / Recall / F1 | 링크 위치 집합의 TP/예측 수, TP/정답 수, 조화평균. 정답·예측이 모두 비면 N/A; 정답이 있는데 예측이 비면 Precision/Recall/F1은 0 |
| False Positive Rate | 물리 상태가 `NO_FAULT`인 유효 사례 중 `FAULT_DETECTED` 비율 |
| Evidence Validity | 제출한 근거 ID 중 실제 제공된 ID의 비율; 근거가 비면 N/A. 의미적 타당성을 뜻하지 않음 |
| Hallucination Rate | 해당 방법·출처의 전체 제출 중 존재하지 않는 라우터/링크 ID로 거부된 비율 |
| Abstention Appropriateness | `INSUFFICIENT_EVIDENCE` 보류 여부와 관측 수준의 기대 보류 여부 일치 비율 |
| Additional Observation Count | 세션에 실제 승인된 추가 관측 항목 수 |
| Response Time | 사용자가 별도로 기록한 모델 응답 시간의 평균; 미입력은 N/A |
| Total Manual Time | 사용자가 기록한 전체 복사·대화·입력 시간의 평균; 미입력은 N/A |

오류 제출은 성능 정확도 분모에서 제외하고 오류 유형과 환각률에 남긴다. 집계는 Method A, B/C의 `manual_web_unverified`, B/C의 `kimi_code_agent`, B/C의 `mock_test`를 **각각 별도 그룹**으로 계산한다. 모델의 `uncertainty`는 보정된 확률이 아니다. 실제 시뮬레이터에 복구 조치를 적용해 성공을 확인하지 않았으므로 복구 성공률은 계산하지 않는다.

## Kimi Code 에이전트 자동 수집

팀이 보유한 **Kimi Code 멤버십 키**로 결제 없이 실제 Kimi 응답을 자동 수집한다. Kimi 문서는 이 키를 Claude Code 등 코딩 에이전트에서 사용하도록 안내하고, 자체 제품에서 직접 호출할 때는 Open Platform을 쓰도록 안내한다. 따라서 백엔드에 Kimi Provider를 추가하지 않고, `scripts/run_kimi_agent_evaluation.py`가 **Claude Code CLI(`claude -p`)를 Kimi Code 엔드포인트(`ANTHROPIC_BASE_URL`)로 연결**해 호출한다. 클라이언트 식별자는 변경하지 않는다.

- **블라인드 격리:** 각 호출은 빈 임시 폴더에서 `--tools ""`, `--strict-mcp-config`, `--setting-sources ""`, `--disable-slash-commands`, `--no-session-persistence`로 실행한다. 에이전트는 파일·저장소·정답을 읽을 수 없고 프롬프트 텍스트만 받는다. 코딩 도우미 기본 시스템 프롬프트 대신 짧은 중립 지시문을 사용한다.
- **동일 파이프라인:** 프롬프트, 관측 필터, 응답 검증, 평가 지표는 수동 방식과 동일한 `DiagnosisService`를 사용한다. 사례는 `scenarios.py`의 10개 개발 사례이며 각 사례마다 A(규칙)·B(최초 관측)·C(추가 관측 1회)를 기록한다.
- **Method C 추가 조회:** B가 유효한 `requested_observations`를 냈으면 그것을 사용(`model_requested`)하고, 없거나 형식 오류이면 `recent_events`·`snapshot` 기본 요청(`fallback_default`)을 사용한다. 어떤 경로였는지 `run_log.json`에 남긴다. 호출은 상태가 없으므로 C 프롬프트에는 원래 프롬프트, B의 원문 응답, 추가 관측을 함께 넣는다.
- **기록:** 출처는 `kimi_code_agent`로 저장한다. 에이전트 호출 자체가 실패하면 가짜 기록을 만들지 않고 `run_log.json`의 `agent_error`와 `summary.json`의 `agent_errors`에 남긴다. 응답 시간은 CLI 호출 전체의 실측 시간이다.
- **설정:** `.env`(Git 제외)에 `KIMI_CODE_API_KEY`를 넣는다. 선택 항목은 `KIMI_CODE_BASE_URL`(기본 `https://api.kimi.ai/coding/`), `KIMI_CODE_MODEL`(기본 `kimi-for-coding`, 멤버십 등급에 따라 `k3.1-pro` 등)이다. `--check`로 키·엔드포인트·모델을 먼저 확인한다.

한계: 응답은 Claude Code 하네스를 거친 Kimi 응답이므로 Kimi 웹 대화나 Open Platform 직접 호출과 완전히 같은 조건은 아니다. 개발 사례 수가 작아 통계적 일반화는 할 수 없다. 멤버십 빈도 제한 때문에 사례 사이에 지연(`--delay`)을 둔다. 자연어 근거의 타당성은 여전히 수동 검토 대상이다.

## 개발 사례와 최종 평가

`backend/diagnosis/scenarios.py`의 10개 **개발용** 사례는 독립 `SimulationService`와 기존 4/8/12 라우터 OSPF 엔진으로 정상, 단일/다중 링크 장애, 비용 변경, 복구, 분할, 일시적 LSDB 차이, 허위 신고, 불완전·상충 관측을 만든다. 웹 UI의 현재 상태는 바꾸지 않는다. 일시적 LSDB 사례의 실제 물리 원인은 링크 장애이므로, 독립적인 물리 LSDB 고장이라고 주장하지 않는다. 평가용 ROLE 5 자료가 추가되면 개발용 사례와 분리하고 최종 정답을 규칙·프롬프트 조정에 사용하지 않는다.

최종 실험은 동일 조건에서 A/B를 비교하고, B 제출 후 필요한 경우 C를 진행한다. 요청 횟수와 사람이 소요한 시간을 기록한다. 실제 Kimi 응답을 수집·검증한 뒤에만 성능 수치를 계산해 보고한다.
