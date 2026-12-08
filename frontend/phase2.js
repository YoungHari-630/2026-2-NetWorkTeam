/* Live OSPF controls layered onto the existing graph and route UI. */
"use strict";

const P2_TEXT = {
  ko: {
    topologyTitle: "토폴로지 편집", topologyHelp: "라우터나 링크를 추가·삭제하면 시뮬레이션이 초기화됩니다.",
    preset: "토폴로지", export: "JSON 내보내기", routerId: "라우터 ID", addRouter: "라우터 추가",
    deleteRouter: "라우터 삭제", link: "링크", source: "출발지", target: "도착지", cost: "비용", linkId: "링크 ID (삭제)",
    addLink: "링크 추가/비용 수정", deleteLink: "링크 삭제", clear: "기본 토폴로지", import: "JSON 불러오기",
    routingTitle: "OSPF 라우팅 테이블", routingHelp: "선택한 라우터의 현재 LSDB로 계산된 경로입니다.",
    router: "라우터", destination: "목적지", nextHop: "다음 홉", totalCost: "총 비용", path: "전체 경로",
    reachability: "도달성", eventsTitle: "OSPF 이벤트 로그", eventsHelp: "링크 상태 변경과 LSA 전파를 시간순으로 확인합니다.",
    eventType: "이벤트 유형", play: "재생", pause: "일시정지", next: "다음 이벤트", speed: "재생 속도", pending: "대기 이벤트",
    lsdbTitle: "라우터 LSDB", lsdbHelp: "선택한 라우터가 현재 알고 있는 LSA입니다.",
    origin: "LSA 출처", sequence: "시퀀스", advertisedLinks: "광고 링크", statusCost: "상태 / 비용",
    updated: "생성 시간", lsdbLiveNote: "서버의 독립적인 라우터별 LSDB입니다.",
    diagnosticTitle: "Kimi 장애 진단", unconnected: "API 미연결", diagnosticNote: "ROLE 4용 표시 영역입니다. 현재 진단은 생성하지 않습니다.",
    faultType: "장애 유형", faultLocation: "발생 위치", evidence: "판단 근거", moreInfo: "추가 정보 필요",
    uncertainty: "불확실성", recovery: "복구 제안", connected: "실제 API", offline: "서버 연결 실패",
    noTopology: "라우터를 추가하면 시뮬레이션을 시작할 수 있습니다.", loading: "불러오는 중…",
    unavailable: "서버 연결이 필요합니다.", reachable: "도달 가능", unreachable: "도달 불가", all: "전체",
    noEvents: "아직 처리된 이벤트가 없습니다.", converged: "재수렴 완료", converging: "재수렴 진행 중",
    partitioned: "네트워크 분할", connectedNetwork: "네트워크 연결", waiting: "실행 대기",
    routerAdded: "라우터를 서버에 추가했습니다.", routerDeleted: "라우터를 서버에서 삭제했습니다.",
    linkAdded: "링크를 서버에 추가했습니다.", linkDeleted: "링크를 서버에서 삭제했습니다.",
    costChanged: "링크 비용 변경 이벤트가 생성되었습니다.", invalidId: "중복되지 않는 라우터 ID를 입력하세요.",
    invalidLink: "서로 다른 라우터와 양의 정수 비용을 입력하세요.", notFound: "대상을 선택하세요.",
    importError: "유효한 토폴로지 JSON을 선택하세요.", imported: "토폴로지를 서버에 불러왔습니다.",
    exported: "현재 서버 토폴로지를 내보냈습니다.", noMoreEvents: "대기 중인 이벤트가 없습니다."
  },
  en: {
    topologyTitle: "Topology editor", topologyHelp: "Adding or removing routers or links starts a new simulation.",
    preset: "Topology", export: "Export JSON", routerId: "Router ID", addRouter: "Add router",
    deleteRouter: "Delete router", link: "Link", source: "Source", target: "Target", cost: "Cost", linkId: "Link ID (delete)",
    addLink: "Add link / change cost", deleteLink: "Delete link", clear: "Basic topology", import: "Import JSON",
    routingTitle: "OSPF routing table", routingHelp: "Routes calculated from the selected router's current LSDB.",
    router: "Router", destination: "Destination", nextHop: "Next hop", totalCost: "Total cost", path: "Full path",
    reachability: "Reachability", eventsTitle: "OSPF event log", eventsHelp: "Review link changes and LSA propagation in chronological order.",
    eventType: "Event type", play: "Play", pause: "Pause", next: "Next event", speed: "Playback speed", pending: "Pending events",
    lsdbTitle: "Router LSDB", lsdbHelp: "LSAs currently known to the selected router.",
    origin: "LSA origin", sequence: "Sequence", advertisedLinks: "Advertised links", statusCost: "Status / cost",
    updated: "Originated at", lsdbLiveNote: "The server's independent per-router LSDB.",
    diagnosticTitle: "Kimi fault diagnosis", unconnected: "API not connected", diagnosticNote: "Display area reserved for Role 4. No diagnosis is generated.",
    faultType: "Fault type", faultLocation: "Location", evidence: "Evidence", moreInfo: "More information needed",
    uncertainty: "Uncertainty", recovery: "Recovery suggestion", connected: "Live API", offline: "Server unavailable",
    noTopology: "Add a router to start the simulation.", loading: "Loading…", unavailable: "Server connection required.",
    reachable: "Reachable", unreachable: "Unreachable", all: "All", noEvents: "No events processed yet.",
    converged: "Reconverged", converging: "Reconverging", partitioned: "Network partitioned",
    connectedNetwork: "Network connected", waiting: "Ready", routerAdded: "Router added on the server.",
    routerDeleted: "Router deleted on the server.", linkAdded: "Link added on the server.",
    linkDeleted: "Link deleted on the server.", costChanged: "Link cost change event created.",
    invalidId: "Enter a unique router ID.", invalidLink: "Choose different routers and a positive integer cost.",
    notFound: "Select an item.", importError: "Choose valid topology JSON.", imported: "Topology imported on the server.",
    exported: "Current server topology exported.", noMoreEvents: "No events are pending."
  }
};

const p2 = {
  online: true, initialized: false, snapshot: null, events: [], routes: null, lsdb: null,
  focus: null, focusRecords: [], playing: false, timer: null, busy: false, panelToken: 0, noticeKey: null,
};
const p2t = (key) => P2_TEXT[state.language]?.[key] || P2_TEXT.en[key] || key;
const apiPost = (path, payload) => requestJson(path, {
  method: "POST", ...(payload === undefined ? {} : { body: JSON.stringify(payload) }),
});
const apiPut = (path, payload) => requestJson(path, { method: "PUT", body: JSON.stringify(payload) });

function p2Message(message, error = false) {
  $("editor-message").textContent = message;
  $("editor-message").dataset.error = String(error);
  p2.noticeKey = Object.keys(P2_TEXT[state.language] || {}).find(key => p2t(key) === message) || null;
}

function p2Error(error) {
  p2Message(error?.message || friendlyNetworkError(error), true);
  setConnection("error", "apiErrorStatus", error?.status ? "httpStatusError" : "networkError", { status: error?.status });
  if (!error?.status) {
    pauseEvents();
    p2.online = false;
    p2.snapshot = null; p2.events = []; p2.routes = null; p2.lsdb = null;
    p2.focus = null; p2.focusRecords = [];
    renderP2();
  }
}

function selectOptions(id, ids) {
  const select = $(id), previous = select.value;
  select.replaceChildren(...ids.map(value => new Option(value, value)));
  if (ids.includes(previous)) select.value = previous;
}

function refreshEditorOptions() {
  const routers = state.topology?.routers || [], links = state.topology?.links || [];
  const ids = routers.map(router => router.id);
  for (const id of ["link-source", "link-target", "table-router", "lsdb-router"]) selectOptions(id, ids);
  const choice = $("link-choice"), previous = choice.value;
  choice.replaceChildren(...links.map(link => new Option(`${link.id} · ${link.source}—${link.target}`, link.id)));
  if (links.some(link => link.id === previous)) choice.value = previous;
  if (!state.selectedLinkId && links.length) selectLink(choice.value);
  $("calculate-button").disabled = !p2.online || !ids.length;
  for (const id of ["toggle-link-button", "reset-button", "export-topology", "add-router", "delete-router", "add-link", "delete-link", "import-topology", "play-events", "next-event"]) {
    $(id).disabled = !p2.online;
  }
  if (!state.selectedLinkId) $("toggle-link-button").disabled = true;
  const inspector = $("inspect-link");
  inspector.replaceChildren(...links.map(link => new Option(`${link.source} – ${link.target}`, link.id)));
  inspector.value = state.selectedLinkId || "";
  inspector.disabled = !links.length;
}

function renderP2() {
  if (!state.topology) return;
  if (p2.noticeKey) $("editor-message").textContent = p2t(p2.noticeKey);
  document.querySelectorAll("[data-p2]").forEach(el => {
    if (P2_TEXT[state.language]?.[el.dataset.p2]) el.textContent = p2t(el.dataset.p2);
  });
  const labels = state.language === "ko"
    ? ["기본 · 4개", "링 · 8개", "메시 · 12개", "사용자 정의"]
    : ["Basic · 4 routers", "Ring · 8 routers", "Mesh · 12 routers", "Custom"];
  [...$("topology-preset").options].forEach((option, index) => { option.textContent = labels[index]; });
  if (p2.snapshot) $("topology-preset").value = p2.snapshot.preset;
  for (const id of ["data-mode", "event-mode", "lsdb-mode"]) {
    $(id).textContent = p2.online ? p2t("connected") : p2t("offline");
    $(id).className = `mode-badge ${p2.online ? "" : "mock-badge"}`;
  }
  document.querySelector('[data-p2="lsdbLiveNote"]').textContent = p2.online ? p2t("lsdbLiveNote") : p2t("unavailable");
  refreshEditorOptions();
  renderSnapshotStatus();
  renderEventList();
  renderRoutingTable();
  renderLsdb();
  highlightEvent();
}

function renderSnapshotStatus() {
  const snapshot = p2.snapshot;
  $("sim-clock").textContent = snapshot
    ? `t = ${snapshot.time} · #${snapshot.step} · ${p2t("pending")} ${snapshot.pending_events.length}`
    : "—";
  $("convergence-state").textContent = !snapshot?.simulation_ready ? p2t("waiting")
    : snapshot.convergence.converged ? p2t("converged") : p2t("converging");
  if (!p2.online) $("convergence-state").textContent = p2t("unavailable");
  $("partition-state").textContent = !p2.online ? "—" : snapshot?.partition.partitioned ? p2t("partitioned") : p2t("connectedNetwork");
  $("current-event").textContent = p2.focus ? `${eventName(p2.focus)} · ${p2.focus.router_id || p2.focus.related_link || "—"}` : "—";
}

function eventName(event) {
  const names = {
    link_failure: ["링크 장애", "Link failure"], link_recovery: ["링크 복구", "Link recovery"],
    link_cost_change: ["비용 변경", "Cost change"], lsa_generation: ["LSA 생성", "LSA generation"],
    lsa_transmission: ["LSA 전송", "LSA transmission"], lsa_reception: ["LSA 수신", "LSA reception"],
    lsa_rejected: ["LSA 거부", "LSA rejected"], lsa_dropped: ["LSA 손실", "LSA dropped"],
    lsdb_update: ["LSDB 갱신", "LSDB update"], spf_calculation: ["SPF 계산", "SPF calculation"],
    routing_table_update: ["라우팅 표 갱신", "Routing table update"],
    convergence_status_change: ["수렴 상태 변경", "Convergence status change"],
    simulation_initialized: ["시뮬레이션 초기화", "Simulation initialized"],
  };
  return names[event.event_type]?.[state.language === "ko" ? 0 : 1] || event.event_type.replaceAll("_", " ");
}

function renderEventList() {
  const type = $("event-filter"), router = $("event-router-filter");
  const oldType = type.value || "all", oldRouter = router.value || "all";
  const types = [...new Set(p2.events.map(event => event.event_type))];
  const routers = [...new Set(p2.events.map(event => event.router_id).filter(Boolean))];
  type.replaceChildren(new Option(p2t("all"), "all"), ...types.map(value => new Option(eventName({ event_type: value }), value)));
  router.replaceChildren(new Option(p2t("all"), "all"), ...routers.map(value => new Option(value, value)));
  type.value = types.includes(oldType) ? oldType : "all";
  router.value = routers.includes(oldRouter) ? oldRouter : "all";
  const visible = p2.events.filter(event =>
    (type.value === "all" || event.event_type === type.value) &&
    (router.value === "all" || event.router_id === router.value));
  const list = $("event-list");
  list.replaceChildren(...visible.map(event => {
    const item = document.createElement("li"), title = document.createElement("strong"), detail = document.createElement("span");
    item.className = "event-entry";
    title.textContent = `#${event.record_id} · t=${event.time} · ${eventName(event)}`;
    detail.textContent = `${event.router_id || "—"} ${event.related_link ? `· ${event.related_link}` : ""} · ${event.description}`;
    item.append(title, detail);
    return item;
  }));
  if (!visible.length) {
    const empty = document.createElement("li"); empty.className = "empty-row"; empty.textContent = p2.online ? p2t("noEvents") : p2t("unavailable"); list.append(empty);
  }
}

function renderRoutingTable() {
  const body = $("routing-rows");
  body.replaceChildren();
  const entries = p2.routes?.entries;
  if (!entries) {
    const row = body.insertRow(), cell = row.insertCell(); cell.colSpan = 5;
    cell.textContent = !p2.online ? p2t("unavailable") : state.topology?.routers.length ? p2t("loading") : p2t("noTopology");
    return;
  }
  for (const entry of entries) {
    const row = body.insertRow();
    const values = [entry.destination, entry.next_hop || "—", entry.total_cost ?? "—", entry.path.join(" → ") || "—", entry.reachable ? p2t("reachable") : p2t("unreachable")];
    values.forEach((value, index) => { row.insertCell().textContent = value; if (index === 4) row.cells[index].className = entry.reachable ? "reachable-cell" : "unreachable-cell"; });
  }
}

function renderLsdb() {
  const body = $("lsdb-rows"); body.replaceChildren();
  if (!p2.lsdb) {
    const row = body.insertRow(), cell = row.insertCell(); cell.colSpan = 5;
    cell.textContent = !p2.online ? p2t("unavailable") : state.topology?.routers.length ? p2t("loading") : p2t("noTopology");
    return;
  }
  for (const lsa of p2.lsdb.lsas) {
    const row = body.insertRow();
    const values = [
      lsa.origin_router_id, lsa.sequence_number,
      lsa.links.map(link => `${lsa.origin_router_id}—${link.neighbor_id}`).join(", ") || "—",
      lsa.links.map(link => `${link.active ? "up" : "down"} / ${link.cost}`).join(", ") || "—",
      `t=${lsa.timestamp}`,
    ];
    values.forEach(value => { row.insertCell().textContent = value; });
  }
}

function highlightEvent() {
  if (!state.cy) return;
  state.cy.elements().removeClass("phase2-focus-link phase2-focus-router");
  for (const record of p2.focusRecords) {
    if (record.related_link) state.cy.getElementById(record.related_link).addClass("phase2-focus-link");
    for (const id of [record.router_id, record.details?.to_router]) {
      if (id) state.cy.getElementById(id).addClass("phase2-focus-router");
    }
  }
}

async function refreshRouterPanels() {
  const token = ++p2.panelToken;
  const routeRouter = $("table-router").value, lsdbRouter = $("lsdb-router").value;
  p2.routes = null; p2.lsdb = null; renderRoutingTable(); renderLsdb();
  if (!p2.online || !routeRouter || !lsdbRouter) return;
  try {
    const [routes, lsdb] = await Promise.all([
      requestJson(`/api/routers/${encodeURIComponent(routeRouter)}/routes`),
      requestJson(`/api/routers/${encodeURIComponent(lsdbRouter)}/lsdb`),
    ]);
    if (token !== p2.panelToken) return;
    p2.routes = routes; p2.lsdb = lsdb; renderRoutingTable(); renderLsdb();
  } catch (error) { if (token === p2.panelToken) p2Error(error); }
}

async function refreshAll(focusRecords = null) {
  try {
    const [snapshot, history] = await Promise.all([
      requestJson("/api/simulation/snapshot"), requestJson("/api/simulation/history"),
    ]);
    p2.online = true;
    p2.snapshot = snapshot;
    p2.events = history.events;
    p2.focusRecords = focusRecords || (history.events.length ? [history.events.at(-1)] : []);
    p2.focus = p2.focusRecords.at(-1) || null;
    state.topology = snapshot.topology;
    state.route = null;
    setConnection("connected", "connectedStatus", "topologyLoaded");
    render();
    await refreshRouterPanels();
    document.dispatchEvent(new CustomEvent("network-snapshot-updated", { detail: { snapshot } }));
  } catch (error) { p2Error(error); }
}

function pauseEvents() {
  const wasPlaying = p2.playing;
  p2.playing = false;
  if (p2.timer) clearTimeout(p2.timer);
  p2.timer = null;
  if (wasPlaying) document.dispatchEvent(new CustomEvent("network-playback-state", { detail: { playing: false } }));
}

async function nextEvent() {
  if (!p2.online || p2.busy) return false;
  p2.busy = true;
  try {
    const result = await apiPost("/api/simulation/step");
    if (!result.processed) { p2Message(p2t("noMoreEvents")); return false; }
    await refreshAll(result.processed.records);
    return true;
  } catch (error) { p2Error(error); return false; }
  finally { p2.busy = false; }
}

async function playEvents() {
  pauseEvents(); p2.playing = true;
  document.dispatchEvent(new CustomEvent("network-playback-state", { detail: { playing: true } }));
  async function tick() {
    if (!p2.playing) return;
    const advanced = await nextEvent();
    if (!advanced || !p2.playing) { pauseEvents(); return; }
    p2.timer = setTimeout(tick, Number($("play-speed").value));
  }
  await tick();
}

async function selectPreset(preset) {
  pauseEvents();
  try {
    if (preset === "custom") await apiPut("/api/topology", { routers: [], links: [] });
    else await apiPost("/api/topology/select", { preset });
    await refreshAll();
  } catch (error) { p2Error(error); renderP2(); }
}

async function mutateTopology(change, message) {
  if (!p2.online) { p2Message(p2t("unavailable"), true); return; }
  const topology = TopologyMockAdapter.copy(state.topology);
  change(topology);
  if (!(topology.routers.length === 0 && topology.links.length === 0) && !TopologyMockAdapter.validate(topology)) {
    p2Message(p2t("invalidLink"), true); return;
  }
  try { await apiPut("/api/topology", topology); await refreshAll(); p2Message(p2t(message)); }
  catch (error) { p2Error(error); }
}

function addRouter() {
  const id = $("router-id-input").value.trim();
  if (!id || state.topology.routers.some(router => router.id === id)) { p2Message(p2t("invalidId"), true); return; }
  mutateTopology(topology => topology.routers.push({ id }), "routerAdded");
  $("router-id-input").value = "";
}

function deleteRouter() {
  const id = $("router-id-input").value.trim() || $("table-router").value;
  if (!state.topology.routers.some(router => router.id === id)) { p2Message(p2t("notFound"), true); return; }
  mutateTopology(topology => {
    topology.routers = topology.routers.filter(router => router.id !== id);
    topology.links = topology.links.filter(link => link.source !== id && link.target !== id);
  }, "routerDeleted");
}

async function addLink() {
  const source = $("link-source").value, target = $("link-target").value, cost = Number($("link-cost").value);
  if (!source || !target || source === target || !Number.isInteger(cost) || cost <= 0) {
    p2Message(p2t("invalidLink"), true); return;
  }
  const existing = state.topology.links.find(link => (link.source === source && link.target === target) || (link.source === target && link.target === source));
  if (existing) {
    try { await apiPost("/api/links/cost", { link_id: existing.id, cost }); await refreshAll(); p2Message(p2t("costChanged")); }
    catch (error) { p2Error(error); }
  } else {
    await mutateTopology(topology => topology.links.push({ id: `${source}-${target}`, source, target, cost, active: true }), "linkAdded");
  }
}

function deleteLink() {
  const id = $("link-choice").value;
  if (!id) { p2Message(p2t("notFound"), true); return; }
  mutateTopology(topology => { topology.links = topology.links.filter(link => link.id !== id); }, "linkDeleted");
}

function downloadTopology() {
  const blob = new Blob([JSON.stringify(state.topology, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob), anchor = document.createElement("a");
  anchor.href = url; anchor.download = "topology.json"; anchor.click(); URL.revokeObjectURL(url);
  p2Message(p2t("exported"));
}

async function importTopology(file) {
  try {
    const topology = JSON.parse(await file.text());
    if (!TopologyMockAdapter.validate(topology)) throw new Error(p2t("importError"));
    await apiPut("/api/topology", topology);
    await refreshAll(); p2Message(p2t("imported"));
  } catch (error) { p2Error(error); }
}

function selectNode(routerId) {
  $("table-router").value = routerId; $("lsdb-router").value = routerId;
  refreshRouterPanels();
  state.cy?.nodes().removeClass("selected-router");
  state.cy?.getElementById(routerId).addClass("selected-router");
}

function renderDiagnosis(payload = {}) {
  const fields = { type: "diagnosis-type", location: "diagnosis-location", evidence: "diagnosis-evidence",
    more_info_needed: "diagnosis-more-info", uncertainty: "diagnosis-uncertainty", recovery_suggestion: "diagnosis-recovery" };
  Object.entries(fields).forEach(([key, id]) => { $(id).textContent = payload[key] == null ? "—" : String(payload[key]); });
}
window.renderKimiDiagnosis = renderDiagnosis;

// Keep the ROLE 3 graph, route result, controls, and translations. Only their
// Phase 2 data source and the three buttons with obsolete handlers change.
const baseRender = render;
render = function () {
  baseRender();
  if (!state.topology) return;
  if (!p2.initialized) {
    p2.initialized = true;
    p2.online = state.connection.mode === "connected";
    if (p2.online) refreshAll();
  }
  if (state.cy && !state.cy._phase2NodeHandler) {
    state.cy.on("tap", "node", event => selectNode(event.target.id()));
    state.cy._phase2NodeHandler = true;
  }
  if (state.cy && state.topology.routers.length > 4) {
    state.cy.layout({ name: "concentric", fit: false, minNodeSpacing: 45, concentric: node => node.degree(), levelWidth: () => 2 }).run();
    fitGraph();
  }
  renderP2();
};
const baseSetLanguage = setLanguage;
setLanguage = function (language) { baseSetLanguage(language); renderP2(); };

for (const id of ["toggle-link-button", "reset-button", "calculate-button"]) {
  const original = $(id); original.replaceWith(original.cloneNode(true));
}
$("toggle-link-button").addEventListener("click", async () => {
  if (!p2.online || !state.selectedLinkId) return;
  pauseEvents();
  try {
    await apiPost("/api/links/toggle", { link_id: state.selectedLinkId });
    await refreshAll();
  } catch (error) { p2Error(error); }
});
$("reset-button").addEventListener("click", async () => {
  pauseEvents();
  try { await apiPost("/api/simulation/reset"); await refreshAll(); }
  catch (error) { p2Error(error); }
});
$("calculate-button").addEventListener("click", async () => {
  if (!p2.online) { p2Message(p2t("unavailable"), true); return; }
  await calculateRoute();
  if (state.route?.error) p2Error({ message: state.route.errorDetail, status: state.route.errorStatus });
});
$("topology-preset").addEventListener("change", event => selectPreset(event.target.value));
$("add-router").addEventListener("click", addRouter);
$("delete-router").addEventListener("click", deleteRouter);
$("add-link").addEventListener("click", addLink);
$("delete-link").addEventListener("click", deleteLink);
$("clear-topology").addEventListener("click", () => selectPreset("basic"));
$("export-topology").addEventListener("click", downloadTopology);
$("import-topology").addEventListener("change", event => {
  if (event.target.files[0]) importTopology(event.target.files[0]);
  event.target.value = "";
});
$("table-router").addEventListener("change", refreshRouterPanels);
$("lsdb-router").addEventListener("change", refreshRouterPanels);
$("link-choice").addEventListener("change", event => selectLink(event.target.value));
$("inspect-link").addEventListener("change", event => selectLink(event.target.value));
$("event-filter").addEventListener("change", renderEventList);
$("event-router-filter").addEventListener("change", renderEventList);
$("play-events").addEventListener("click", playEvents);
$("pause-events").addEventListener("click", pauseEvents);
$("next-event").addEventListener("click", async () => { pauseEvents(); await nextEvent(); });
$("zoom-in").addEventListener("click", () => state.cy?.zoom({ level: Math.min(state.cy.zoom() * 1.2, state.cy.maxZoom()), renderedPosition: { x: $("cy").clientWidth / 2, y: $("cy").clientHeight / 2 } }));
$("zoom-out").addEventListener("click", () => state.cy?.zoom({ level: Math.max(state.cy.zoom() / 1.2, state.cy.minZoom()), renderedPosition: { x: $("cy").clientWidth / 2, y: $("cy").clientHeight / 2 } }));
