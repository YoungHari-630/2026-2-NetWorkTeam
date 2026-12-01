/* ROLE 4 manual Kimi workflow. No API key, provider call, or mock result. */
"use strict";

const diagnosisUi = { session: null, additional: null, comparisons: [], result: null };
const D4 = {
  ko: {
    mode: "수동 웹 모드 · API 키 없음", help: "현재 상태를 고정해 프롬프트를 복사하고 Kimi 웹사이트에 직접 입력하세요. JSON 응답을 이곳에 붙여넣습니다. Kimi API 호출은 없습니다.",
    level: "관측 정보 수준", method: "진단 방식", create: "진단 요청 생성", empty: "고정된 진단 세션이 없습니다.",
    prompt: "Kimi에 전달할 프롬프트", copyPrompt: "프롬프트 복사", exportPrompt: "프롬프트 저장", openKimi: "Kimi 열기",
    additional: "추가 관측 요청 JSON", extract: "허용된 관측 정보 추출", followup: "같은 Kimi 대화에 전달할 추가 정보", copyFollowup: "추가 정보 복사",
    response: "Kimi JSON 응답", sourceLabel: "응답 출처", manualSource: "Kimi 웹 · 수동", mockSource: "Mock · 개발 테스트 전용",
    model: "Kimi 웹사이트의 모델명", responseTime: "모델 응답 시간(초, 선택)", totalTime: "전체 수동 소요 시간(초, 선택)",
    import: "응답 JSON 파일 불러오기", validate: "검증 및 비교", exportJson: "결과 JSON 저장", exportCsv: "결과 CSV 저장",
    frozen: "고정된 시점", live: "현재 화면 단계", noServer: "서버 연결이 필요합니다.", noSession: "먼저 진단 요청을 생성하세요.",
    copied: "복사했습니다.", copyFailed: "복사에 실패했습니다. 텍스트를 직접 선택해 복사하세요.",
    rule: "규칙 기반", manual: "제출된 응답", truth: "실제 장애 정답", evaluation: "평가",
    noManual: "Kimi 응답을 검증하면 정답과 비교 결과가 표시됩니다.",
    source: "수동 입력이며 실제 Kimi 출처는 시스템이 확인할 수 없습니다.",
    additionalReady: "추가 정보가 추출됐습니다. 같은 Kimi 대화로 복사해 보내세요.",
    invalidJson: "요청 JSON을 확인하세요.", saveAfter: "Kimi 응답 검증 후 내보낼 수 있습니다.",
  },
  en: {
    mode: "Manual web mode · no API key", help: "Freeze this state, copy the prompt into the Kimi website yourself, and paste its JSON response here. No Kimi API is called.",
    level: "Observation level", method: "Method", create: "Create diagnosis", empty: "No frozen diagnosis session.",
    prompt: "Prompt for Kimi", copyPrompt: "Copy prompt", exportPrompt: "Download prompt", openKimi: "Open Kimi",
    additional: "Additional observation request JSON", extract: "Extract allowed observations", followup: "Follow-up for the same Kimi chat", copyFollowup: "Copy follow-up",
    response: "Kimi JSON response", sourceLabel: "Response source", manualSource: "Kimi web · manual", mockSource: "Mock · development test only",
    model: "Model shown by Kimi", responseTime: "Model response seconds (optional)", totalTime: "Total manual seconds (optional)",
    import: "Import response JSON", validate: "Validate and compare", exportJson: "Export results JSON", exportCsv: "Export results CSV",
    frozen: "Frozen step", live: "Current UI step", noServer: "A server connection is required.", noSession: "Create a diagnosis session first.",
    copied: "Copied.", copyFailed: "Copy failed. Select and copy the text manually.",
    rule: "Rule-based", manual: "Submitted response", truth: "Ground truth", evaluation: "Evaluation",
    noManual: "The comparison and ground truth appear after a Kimi response is validated.",
    source: "This is a manual submission; the system cannot verify that it came from Kimi.",
    additionalReady: "Additional information extracted. Copy it into the same Kimi chat.",
    invalidJson: "Check the request JSON.", saveAfter: "Validate a Kimi response before exporting.",
  },
};
function d4t(key) { return (D4[state.language] || D4.ko)[key]; }
const d4 = id => document.getElementById(id);
function d4Request(path, method = "GET", payload) {
  return NetworkApi.request(path, {
    method, ...(payload === undefined ? {} : { body: JSON.stringify(payload) }),
  }, () => d4t("noServer"));
}
function d4Status(text, error = false) {
  const node = d4("diagnosis-session-state");
  node.textContent = text; node.dataset.error = String(error);
}
function d4Display(result) {
  if (!result) {
    diagnosisUi.result = null;
    window.renderKimiDiagnosis({});
    d4Highlight();
    return;
  }
  window.renderKimiDiagnosis({
    type: result.fault_type, location: [...result.suspected_link_ids, ...result.suspected_router_ids].join(", ") || "—",
    evidence: result.evidence_references.join(", ") || result.explanation,
    more_info_needed: result.missing_information.join("; ") || "—",
    uncertainty: result.uncertainty, recovery_suggestion: result.recommended_actions.join("; ") || "—",
  });
  diagnosisUi.result = result;
  d4Highlight();
}
function d4Highlight() {
  if (!state.cy) return;
  state.cy.elements().removeClass("diagnosis-link diagnosis-router");
  const result = diagnosisUi.result;
  if (!result) return;
  for (const id of result.suspected_link_ids) state.cy.getElementById(id).addClass("diagnosis-link");
  for (const id of result.suspected_router_ids) state.cy.getElementById(id).addClass("diagnosis-router");
}
function d4Comparison() {
  const session = diagnosisUi.session;
  if (!session) { d4("diagnosis-comparison").textContent = ""; return; }
  const rule = session.rule_result;
  const lines = [`${d4t("rule")}: ${rule.diagnosis_status} / ${rule.fault_type} / ${rule.suspected_link_ids.join(", ") || "—"}`];
  if (diagnosisUi.comparisons.length) {
    for (const response of diagnosisUi.comparisons) {
    const experiment = response.experiment, parsed = experiment.parsed_response, truth = response.ground_truth;
    lines.push(`${d4t("manual")} ${experiment.method} [${experiment.provider_mode}]: ${parsed.diagnosis_status} / ${parsed.fault_type} / ${parsed.suspected_link_ids.join(", ") || "—"}`);
    lines.push(`${d4t("evaluation")} ${experiment.method}: ${JSON.stringify(experiment.evaluation, null, 2)}`);
    if (response === diagnosisUi.comparisons.at(-1))
      lines.push(`${d4t("truth")}: ${truth.diagnosis_status} / ${truth.fault_type} / ${truth.link_ids.join(", ") || "—"}`);
    }
    if (diagnosisUi.comparisons.some(item => item.experiment.provider_mode === "manual_web_unverified"))
      lines.push(d4t("source"));
  } else lines.push(d4t("noManual"));
  d4("diagnosis-comparison").textContent = lines.join("\n");
}
function d4Render() {
  const labels = {
    "diagnosis-mode-note": "mode", "diagnosis-help": "help", "diagnosis-level-label": "level",
    "diagnosis-method-label": "method", "diagnosis-create": "create", "diagnosis-prompt-label": "prompt",
    "diagnosis-copy-prompt": "copyPrompt", "diagnosis-export-prompt": "exportPrompt",
    "diagnosis-kimi-link": "openKimi", "diagnosis-additional-label": "additional",
    "diagnosis-additional-submit": "extract", "diagnosis-followup-label": "followup",
    "diagnosis-copy-followup": "copyFollowup", "diagnosis-response-label": "response",
    "diagnosis-source-label": "sourceLabel",
    "diagnosis-model-label": "model", "diagnosis-response-time-label": "responseTime",
    "diagnosis-total-time-label": "totalTime", "diagnosis-import-label": "import",
    "diagnosis-validate": "validate", "diagnosis-export-json": "exportJson",
    "diagnosis-export-csv": "exportCsv",
  };
  for (const [id, key] of Object.entries(labels)) d4(id).textContent = d4t(key);
  d4("diagnosis-source").options[0].textContent = d4t("manualSource");
  d4("diagnosis-source").options[1].textContent = d4t("mockSource");
  d4("diagnosis-mode").textContent = d4("diagnosis-source").value === "mock_test" ? "MOCK TEST" : "MANUAL";
  d4("diagnosis-mode").classList.toggle("mock-badge", d4("diagnosis-source").value === "mock_test");
  const session = diagnosisUi.session;
  if (!session) d4Status(d4t("empty"));
  else d4Status(`${d4t("frozen")} #${session.step}, t=${session.time} · ${d4t("live")} #${p2.snapshot?.step ?? "—"} · ${session.additional_observation_count} extra`);
  const enabled = Boolean(session);
  for (const id of ["diagnosis-copy-prompt", "diagnosis-export-prompt", "diagnosis-additional-submit",
                    "diagnosis-copy-followup", "diagnosis-validate"]) d4(id).disabled = !enabled;
  d4("diagnosis-create").disabled = !p2.online;
  d4("diagnosis-export-json").disabled = !diagnosisUi.comparisons.length;
  d4("diagnosis-export-csv").disabled = !diagnosisUi.comparisons.length;
  d4Comparison();
  d4Highlight();
}
async function d4Create() {
  if (!p2.online) return d4Status(d4t("noServer"), true);
  try {
    const session = await d4Request("/api/diagnosis/sessions", "POST", { level: Number(d4("diagnosis-level").value) });
    diagnosisUi.session = session; diagnosisUi.additional = null; diagnosisUi.comparisons = []; diagnosisUi.result = null;
    d4("diagnosis-prompt").value = session.prompt;
    d4("diagnosis-followup").value = ""; d4("diagnosis-response").value = "";
    window.renderKimiDiagnosis({});
    if (d4("diagnosis-method").value === "A") d4Display(session.rule_result);
    d4Render();
  } catch (error) { d4Status(error.message, true); }
}
async function d4Copy(value) {
  if (!value) return d4Status(d4t("noSession"), true);
  try { await navigator.clipboard.writeText(value); d4Status(d4t("copied")); }
  catch { d4Status(d4t("copyFailed"), true); }
}
function d4Download(filename, content, type) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const anchor = document.createElement("a"); anchor.href = url; anchor.download = filename;
  anchor.click(); URL.revokeObjectURL(url);
}
async function d4Additional() {
  if (!diagnosisUi.session) return d4Status(d4t("noSession"), true);
  let request;
  try {
    const parsed = JSON.parse(d4("diagnosis-additional-request").value);
    request = parsed.requests ? parsed : { requests: parsed.requested_observations || parsed };
  } catch { return d4Status(d4t("invalidJson"), true); }
  try {
    const result = await d4Request(`/api/diagnosis/sessions/${diagnosisUi.session.session_id}/additional`, "POST", request);
    diagnosisUi.additional = result; diagnosisUi.session.additional_observation_count = result.additional_observation_count;
    d4("diagnosis-followup").value = result.followup_prompt;
    d4("diagnosis-method").value = "C";
    d4Render(); d4Status(d4t("additionalReady"));
  } catch (error) { d4Status(error.message, true); }
}
function d4OptionalNumber(id) {
  const text = d4(id).value.trim();
  return text === "" ? null : Number(text);
}
async function d4Submit() {
  const session = diagnosisUi.session;
  if (!session) return d4Status(d4t("noSession"), true);
  if (d4("diagnosis-method").value === "A") { d4Display(session.rule_result); return d4Comparison(); }
  if (!d4("diagnosis-model").value.trim() || !d4("diagnosis-response").value.trim())
    return d4Status(state.language === "ko" ? "모델명과 JSON 응답을 입력하세요." : "Enter a model name and JSON response.", true);
  try {
    const response = await d4Request(`/api/diagnosis/sessions/${session.session_id}/responses`, "POST", {
      method: d4("diagnosis-method").value,
      source: d4("diagnosis-source").value,
      raw_response: d4("diagnosis-response").value,
      model_name: d4("diagnosis-model").value.trim(),
      response_time_seconds: d4OptionalNumber("diagnosis-response-time"),
      total_time_seconds: d4OptionalNumber("diagnosis-total-time"),
    });
    diagnosisUi.comparisons.push(response);
    if (response.experiment.parsed_response.requested_observations.length)
      d4("diagnosis-additional-request").value = JSON.stringify({
        requests: response.experiment.parsed_response.requested_observations,
      }, null, 2);
    d4Display(response.experiment.parsed_response);
    d4Render();
  } catch (error) { d4Status(`${error.category || "validation"}: ${error.message}`, true); }
}
async function d4Export(format) {
  if (!diagnosisUi.comparisons.length) return d4Status(d4t("saveAfter"), true);
  const sessionId = diagnosisUi.session.session_id;
  try {
    const response = await fetch(`${NetworkApi.baseUrl}/api/diagnosis/sessions/${sessionId}/export?format=${format}`);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    d4Download(`diagnosis-${sessionId}.${format}`, await response.text(),
               format === "csv" ? "text/csv" : "application/json");
  } catch (error) { d4Status(error.message, true); }
}

d4("diagnosis-create").addEventListener("click", d4Create);
d4("diagnosis-source").addEventListener("change", d4Render);
d4("diagnosis-method").addEventListener("change", () => {
  if (diagnosisUi.session && !diagnosisUi.comparisons.length)
    d4Display(d4("diagnosis-method").value === "A" ? diagnosisUi.session.rule_result : null);
  d4Render();
});
d4("diagnosis-copy-prompt").addEventListener("click", () => d4Copy(d4("diagnosis-prompt").value));
d4("diagnosis-export-prompt").addEventListener("click", () => {
  if (diagnosisUi.session) d4Download(`kimi-prompt-${diagnosisUi.session.session_id}.txt`,
                                    d4("diagnosis-prompt").value, "text/plain");
});
d4("diagnosis-additional-submit").addEventListener("click", d4Additional);
d4("diagnosis-copy-followup").addEventListener("click", () => d4Copy(d4("diagnosis-followup").value));
d4("diagnosis-validate").addEventListener("click", d4Submit);
d4("diagnosis-response-file").addEventListener("change", async event => {
  if (event.target.files[0]) d4("diagnosis-response").value = await event.target.files[0].text();
  event.target.value = "";
});
d4("diagnosis-export-json").addEventListener("click", () => d4Export("json"));
d4("diagnosis-export-csv").addEventListener("click", () => d4Export("csv"));
const d4BaseRender = render;
render = function () { d4BaseRender(); d4Render(); };
const d4BaseSetLanguage = setLanguage;
setLanguage = function (language) { d4BaseSetLanguage(language); d4Render(); };
d4Render();
