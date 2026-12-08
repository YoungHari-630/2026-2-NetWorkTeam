"use strict";
(() => {
  const text = {
    ko: {title:"네트워크 분석",help:"현재 연결성과 재수렴 시간, 링크 장애·복구의 영향을 확인합니다.",refresh:"분석 새로고침",viewGraph:"그래프에서 보기",baseline:"비교 기준 저장",routeType:"경로 유형",beforePath:"장애 전 경로",currentPath:"현재 경로",pre:"분석 전",loading:"분석 중",ready:"현재 상태 분석",stale:"이전 상태 결과 · 다시 조회 필요",failed:"분석 실패",unavailable:"분석 API 미지원 또는 서버 연결 실패",noData:"분석 데이터 없음",recon:"재수렴 성능",duration:"재수렴 시간",lsa:"LSA 전송",lsdb:"LSDB 갱신",spf:"SPF 실행",routers:"라우팅 표 변경 라우터",protocol:"프로토콜 수렴",ongoing:"수렴 진행 중",converged:"수렴 완료",noEpisode:"재수렴 이벤트 없음",connectivity:"물리 연결성",routerCount:"라우터 수",components:"연결 요소",reachable:"통신 가능 쌍",unreachable:"통신 불가능 쌍",ratio:"연결성 비율",compare:"장애 전후 경로 비교",source:"출발지",dest:"목적지",physical:"물리 Dijkstra 경로",ospf:"출발지 라우터 OSPF 경로",before:"장애 전",after:"현재",cost:"비용",no:"도달 불가",beforeStep:"기준 step",currentStep:"현재 step",critical:"취약 링크 순위",recovery:"복구 우선순위 · 한 링크 복구 시",analyze:"취약 링크 분석 실행",link:"링크",endpoints:"양 끝 라우터",lostPairs:"통신 불가능 쌍 증가",ratioAfter:"장애 후 연결성",costIncrease:"경로 비용 증가",gainPairs:"새로 통신 가능한 쌍",ratioAfterRecovery:"복구 후 연결성",costReduction:"경로 비용 감소",noCandidates:"후보 없음",limitations:"해석 범위",safe:"추천은 읽기 전용이며 실제 링크를 복구하지 않습니다.",emptyBaseline:"비교 기준 Snapshot을 먼저 저장하세요.",limOneStep:"각 후보는 현재 토폴로지에서 링크 하나만 복구했을 때의 한계 이득을 계산합니다.",limNonOptimal:"여러 링크의 조합이나 전역 최적 복구 계획은 계산하지 않습니다.",limZero:"현재 도달성·경로 비용 개선이 0인 링크는 다른 링크 복구만으로 이 분석 목표에서 이득이 생기지 않습니다. 향후 장애 대비 중복성이나 비용 변경은 분석하지 않습니다.",nonadditive:"각 순위는 현재 상태에서 링크 하나만 복구했을 때의 한계 이득입니다. 이득은 비가산적이며, 순위는 여러 링크의 최적 복구 순서가 아닙니다.",zero:"현재 이득 없음",time:"가상 시간 단위",run:"실행",step:"step",saved:"기준 Snapshot 저장 완료",connectionChange:"연결성 변화 (통신 가능 쌍)",recommendationNone:"즉시 추천할 복구 링크가 없습니다.",recommendation:"현재 가장 큰 한 링크 복구 효과: "},
    en: {title:"Network analysis",help:"Review connectivity, reconvergence time, and the impact of link failures and recovery.",refresh:"Refresh analysis",viewGraph:"View on graph",baseline:"Save baseline",routeType:"Route type",beforePath:"Baseline path",currentPath:"Current path",pre:"Not analyzed",loading:"Analyzing",ready:"Current-state analysis",stale:"Previous-state results · refresh required",failed:"Analysis failed",unavailable:"Analysis API unavailable or server connection failed",noData:"No analysis data",recon:"Reconvergence performance",duration:"Reconvergence time",lsa:"LSA transmissions",lsdb:"LSDB updates",spf:"SPF runs",routers:"Routers with route changes",protocol:"Protocol convergence",ongoing:"Converging",converged:"Converged",noEpisode:"No reconvergence episode",connectivity:"Physical connectivity",routerCount:"Routers",components:"Connected components",reachable:"Reachable pairs",unreachable:"Unreachable pairs",ratio:"Connectivity",compare:"Before / after path comparison",source:"Source",dest:"Destination",physical:"Physical Dijkstra path",ospf:"Source router OSPF path",before:"Before",after:"Current",cost:"Cost",no:"Unreachable",beforeStep:"Baseline step",currentStep:"Current step",critical:"Critical link ranking",recovery:"Recovery priority · one-link recovery",analyze:"Analyze critical links",link:"Link",endpoints:"Endpoints",lostPairs:"Increase in unreachable pairs",ratioAfter:"Connectivity after failure",costIncrease:"Comparable path cost increase",gainPairs:"Newly reachable pairs",ratioAfterRecovery:"Connectivity after recovery",costReduction:"Comparable path cost reduction",noCandidates:"No candidates.",limitations:"Scope",safe:"Recommendations are read-only. No link is restored.",emptyBaseline:"Save a baseline snapshot first.",limOneStep:"Each candidate measures the marginal benefit of restoring that link alone from the current topology.",limNonOptimal:"Combinations of multiple links and a globally optimal recovery plan are not computed.",limZero:"A link with zero current reachability or path-cost improvement will not gain either benefit from restoring other links alone. Future-failure redundancy and cost changes are outside this analysis.",nonadditive:"Each rank is the marginal benefit of restoring one link from the current state. Benefits are non-additive; the ranking is not an optimal order for multiple recoveries.",zero:"No current benefit",time:"virtual time units",run:"Run",step:"step",saved:"Baseline snapshot saved",connectionChange:"Connectivity change (reachable pairs)",recommendationNone:"No link is recommended for immediate recovery.",recommendation:"Largest current one-link recovery benefit: "}
  };
  const $ = id => document.getElementById(id);
  const t = k => (text[typeof state !== "undefined" && state.language === "en" ? "en" : "ko"][k] || k);
  const d = {snapshot:null,baseline:null,metrics:null,connectivity:null,critical:null,recovery:null,status:"pre",busy:false,playing:false,refreshPending:false,timer:null,generation:0,highlight:null,highlightKind:null};
  const api = (path, options) => NetworkApi.request(path, options, () => t("unavailable"));
  const unwrap = x => x && x.data && typeof x.data === "object" ? x.data : x;
  const runId = s => s && (s.run_id || s.simulation_run_id || s.runId);
  const same = (a,b) => !!runId(a)&&runId(a)===runId(b)&&Number.isInteger(a.step)&&a.step===b.step;
  const val = x => x == null ? "—" : String(x);
  const pct = x => x == null ? "—" : (Number(x)*100).toFixed(1)+"%";
  function status(s, detail) { d.status=s; $("analysis-status").dataset.state=s; $("analysis-status").textContent=t(s); if(detail!==undefined)$("analysis-message").textContent=detail; }
  function metricRows(target, rows) {
    const box=$(target); box.replaceChildren();
    if(!rows){box.textContent=t("noData");return;}
    rows.forEach(pair=>{const div=document.createElement("div"),label=document.createElement("span"),value=document.createElement("strong");div.className="analysis-metric";label.textContent=pair[0];value.textContent=val(pair[1]);div.append(label,value);box.append(div);});
  }
  function renderMetrics() {
    const ep=(d.metrics && d.metrics.episodes || []).at(-1);
    if(!d.metrics){metricRows("analysis-reconvergence",null);return;}
    if(!ep){$("analysis-reconvergence").textContent=t("noEpisode");return;}
    const duration=ep.duration==null ? val(ep.elapsed_so_far)+" · "+t("time") : val(ep.duration)+" · "+t("time");
    metricRows("analysis-reconvergence",[[t("duration"),duration],[t("lsa"),ep.lsa_transmissions],[t("lsdb"),ep.lsdb_updates],[t("spf"),ep.spf_calculations],[t("routers"),ep.routing_table_changed_router_count ?? (ep.routers_with_routing_table_changes||[]).length],[t("protocol"),ep.status==="ongoing"||ep.convergence_status==="converging"?t("ongoing"):t("converged")]]);
  }
  function connectivity() {
    const c=d.connectivity && (d.connectivity.connectivity||d.connectivity.physical||d.connectivity);
    metricRows("analysis-connectivity",c?[[t("routerCount"),c.router_count],[t("components"),c.component_count],[t("reachable"),val(c.reachable_pairs)+" / "+val(c.total_pairs)],[t("unreachable"),val(c.unreachable_pairs)+" / "+val(c.total_pairs)],[t("ratio"),pct(c.connectivity_ratio)]]:null);
  }
  function table(target, headings, rows, kind) {
    const host = $(target);
    const table = document.createElement("table");
    const head = table.createTHead().insertRow();
    const body = table.createTBody();

    for (const label of headings) {
      const th = document.createElement("th");
      th.scope = "col";
      th.textContent = label;
      head.append(th);
    }
    if (!rows?.length) {
      const cell = body.insertRow().insertCell();
      cell.colSpan = headings.length;
      cell.className = "empty-row";
      cell.textContent = t(rows ? "noCandidates" : "noData");
    }
    for (const row of rows || []) {
      const tr = body.insertRow();
      const button = document.createElement("button");
      button.type = "button";
      button.className = "rank-button";
      button.dataset.analysisLink = row.id;
      button.textContent = row.cells[0];
      tr.insertCell().append(button);
      for (const value of row.cells.slice(1)) {
        tr.insertCell().textContent = val(value);
      }
      tr.addEventListener("click", () => highlight(row.id, kind));
    }
    host.replaceChildren(table);
  }

  function renderRankingSelection() {
    for (const kind of ["critical", "recovery"]) {
      const selected = d.highlightKind === kind;
      $(`analysis-${kind}-graph`).hidden = !selected;
      $(`analysis-${kind}-table`).querySelectorAll(".rank-button").forEach(button => {
        const pressed = selected && button.dataset.analysisLink === d.highlight;
        button.setAttribute("aria-pressed", String(pressed));
        button.closest("tr").classList.toggle("analysis-selected", pressed);
      });
    }
  }

  function highlight(id, kind) {
    if (d.highlight && state.cy) {
      state.cy.getElementById(d.highlight).removeStyle();
    }
    const link = (state.topology?.links || []).find(link => link.id === id);
    const edge = link && state.cy?.getElementById(id);
    d.highlight = edge?.length ? id : null;
    d.highlightKind = d.highlight ? kind : null;
    if (d.highlight) {
      const recoveryCandidate = kind === "recovery" && !link.active;
      edge.style({
        "line-color": recoveryCandidate ? "#9f4b00" : "#6737a0",
        "line-style": recoveryCandidate ? "dashed" : "dotted",
        width: 6, "z-index": 20, opacity: 1,
      });
    }
    renderRankingSelection();
  }
  function recommendation() {
    const note=$("analysis-recommendation-note"),id=d.recovery&&d.recovery.recommended_link;
    note.textContent=!d.recovery?t("noData"):id?t("recommendation")+id:t("recommendationNone");
    note.dataset.state=id?"recommended":"none";
  }
  function rankings() {
    const c=d.critical?.candidates,r=d.recovery?.candidates;
    table("analysis-critical-table",[t("link"),t("endpoints"),t("lostPairs"),t("ratioAfter"),t("costIncrease")],c?.map(x=>({id:x.link_id,cells:["#"+x.rank+" "+x.link_id,x.source_router+"—"+x.target_router,x.newly_unreachable_pairs,pct(x.connectivity_ratio_after_failure),x.total_path_cost_increase]})),"critical");
    table("analysis-recovery-table",[t("link"),t("endpoints"),t("gainPairs"),t("ratioAfterRecovery"),t("costReduction")],r?.map(x=>({id:x.link_id,cells:["#"+x.rank+" "+x.link_id+(x.has_immediate_benefit?"":" · "+t("zero")),x.source_router+"—"+x.target_router,x.newly_reachable_pairs,pct(x.connectivity_ratio_after_recovery),x.total_path_cost_reduction]})),"recovery");
    renderRankingSelection();
    const list=$("analysis-limitations"),limitations=d.recovery&&d.recovery.limitations||[];list.replaceChildren();
    limitations.filter(x=>!x.startsWith("A zero-improvement")&&!x.startsWith("Marginal benefits are not additive")).forEach(x=>{const li=document.createElement("li");const key=x.startsWith("One-step marginal")?"limOneStep":x.startsWith("Not a globally optimal")?"limNonOptimal":x.startsWith("No link is recovered automatically")?"safe":null;li.textContent=key?t(key):x;list.append(li);});
    const li=document.createElement("li");li.textContent=t("nonadditive");list.append(li);
    const zero=limitations.find(x=>x.startsWith("A zero-improvement"));if(zero){const z=document.createElement("li");z.textContent=t("limZero");list.append(z);}
  }
  function path(top,src,dst) {
    const ids=(top&&top.routers||[]).map(x=>x.id);if(!ids.includes(src)||!ids.includes(dst))return {reachable:false,path:[],cost:null};
    const dist=new Map(ids.map(x=>[x,Infinity])),prev=new Map(),done=new Set();dist.set(src,0);
    while(done.size<ids.length){let u=null,best=Infinity;for(const [id,n] of dist)if(!done.has(id)&&n<best){u=id;best=n;}if(u===null||u===dst)break;done.add(u);
      for(const e of top.links.filter(x=>x.active)){const v=e.source===u?e.target:e.target===u?e.source:null;if(v&&best+e.cost<dist.get(v)){dist.set(v,best+e.cost);prev.set(v,u);}}
    }
    if(!Number.isFinite(dist.get(dst)))return {reachable:false,path:[],cost:null};
    const p=[dst];while(p[0]!==src)p.unshift(prev.get(p[0]));return {reachable:true,path:p,cost:dist.get(dst)};
  }
  function ospf(s,src,dst) {const table=s&&s.routing_tables&&s.routing_tables[src],row=Array.isArray(table)?table.find(x=>x.destination===dst):table&&table[dst];return row||{reachable:false,path:[],cost:null};}
  function pairStats(top) {
    const ids=(top&&top.routers||[]).map(r=>r.id), adj=new Map(ids.map(id=>[id,[]]));
    (top&&top.links||[]).filter(e=>e.active).forEach(e=>{if(adj.has(e.source)&&adj.has(e.target)){adj.get(e.source).push(e.target);adj.get(e.target).push(e.source);}});
    const seen=new Set();let pairs=0;
    ids.forEach(id=>{if(seen.has(id))return;const stack=[id],component=[];seen.add(id);while(stack.length){const u=stack.pop();component.push(u);(adj.get(u)||[]).forEach(v=>{if(!seen.has(v)){seen.add(v);stack.push(v);}});}pairs+=component.length*(component.length-1)/2;});
    const total=ids.length*(ids.length-1)/2;return {pairs:pairs,total:total};
  }
  function routeCost(x) {return !x||x.reachable===false||!x.path?.length?"—":val(x.total_cost??x.cost);}
  function compare() {
    const body=$("analysis-compare-body");body.replaceChildren();
    const head=$("analysis-compare-head");head.replaceChildren();
    [t("routeType"),t("beforePath"),t("cost"),t("currentPath"),t("cost")].forEach(x=>{const th=document.createElement("th");th.scope="col";th.textContent=x;head.append(th);});
    if(!d.baseline){$("analysis-compare-note").textContent=t("emptyBaseline");return;}
    const src=$("analysis-source").value,dst=$("analysis-dest").value,b=d.baseline.snapshot,s=d.snapshot;
    const pairs=[[t("physical"),path(b.topology,src,dst),path(s.topology,src,dst)],[t("ospf"),ospf(b,src,dst),ospf(s,src,dst)]];
    pairs.forEach(pair=>{const tr=body.insertRow();[pair[0],pair[1].reachable?pair[1].path.join(" → "):t("no"),routeCost(pair[1]),pair[2].reachable?pair[2].path.join(" → "):t("no"),routeCost(pair[2])].forEach(x=>{const td=tr.insertCell();td.textContent=val(x);});});
    const bs=pairStats(b.topology),cs=pairStats(s&&s.topology);
    $("analysis-compare-note").textContent=t("beforeStep")+": "+b.step+" · "+t("currentStep")+": "+(s&&s.step)+" · "+t("connectionChange")+": "+bs.pairs+" / "+bs.total+" → "+cs.pairs+" / "+cs.total;
  }
  function fillRouters(s) {
    ["analysis-source","analysis-dest"].forEach(id=>{const el=$(id),old=el.value;el.replaceChildren(...((s&&s.topology&&s.topology.routers)||[]).map(r=>new Option(r.id,r.id)));if([...el.options].some(o=>o.value===old))el.value=old;});
    if($("analysis-source").value===$("analysis-dest").value&&$("analysis-dest").options.length>1)$("analysis-dest").selectedIndex=$("analysis-dest").options.length-1;
  }
  function render() {
    document.querySelectorAll("[data-analysis]").forEach(e=>{const k=e.dataset.analysis;if(k==="pre")e.textContent=t(d.status);else e.textContent=t(k);});
    if(d.snapshot){fillRouters(d.snapshot);$("analysis-step").textContent=t("run")+": "+(runId(d.snapshot)||d.snapshot.preset||"—")+" · "+t("step")+": "+(d.snapshot.step??"—");}
    renderMetrics();connectivity();rankings();recommendation();compare();
  }
  async function refresh() {
    if(d.busy){d.refreshPending=true;return;}
    d.busy=true;d.refreshPending=false;const token=++d.generation;status("loading","");
    try {
      const before=await api("/api/simulation/snapshot");
      const results=await Promise.allSettled([api("/api/analysis/reconvergence"),api("/api/analysis/connectivity"),api("/api/analysis/critical-links"),api("/api/analysis/recovery")]);
      const after=await api("/api/simulation/snapshot");if(token!==d.generation)return;
      if(!same(before,after)){status("stale",t("stale"));return;}
      const mismatched=results.some(x=>x.status==="fulfilled"&&!same(unwrap(x.value),after));
      if(mismatched){status("stale",t("stale"));return;}
      d.snapshot=after;d.metrics=results[0].status==="fulfilled"?unwrap(results[0].value):null;d.connectivity=results[1].status==="fulfilled"?unwrap(results[1].value):null;d.critical=results[2].status==="fulfilled"?unwrap(results[2].value):null;d.recovery=results[3].status==="fulfilled"?unwrap(results[3].value):null;render();
      const fails=results.filter(x=>x.status==="rejected");if(fails.length)status(fails.length===4?"unavailable":"failed",fails.map(x=>x.reason&&x.reason.message||t("failed")).join(" · "));else status("ready","");
    } catch(e){if(token===d.generation)status("failed",e.message||t("failed"));}
    finally{d.busy=false;if(d.refreshPending&&!d.playing){d.refreshPending=false;d.timer=setTimeout(refresh,0);}}
  }
  async function saveBaseline(){const token=d.generation;try{const s=await api("/api/simulation/snapshot"),latest=await api("/api/simulation/snapshot");if(token!==d.generation||!same(s,latest))throw new Error(t("stale"));d.baseline={snapshot:s,runId:runId(s)};render();$("analysis-compare-note").textContent=t("saved")+" · "+t("step")+": "+s.step;}catch(e){$("analysis-compare-note").textContent=e.message||t("failed");}}
  function schedule(delay){status("stale","");++d.generation;clearTimeout(d.timer);if(d.playing){d.refreshPending=true;return;}d.timer=setTimeout(()=>{d.timer=null;if(d.busy)d.refreshPending=true;else refresh();},delay??600);}
  function init() {
    $("analysis-refresh").addEventListener("click",refresh);$("analysis-save-baseline").addEventListener("click",saveBaseline);
    $("analysis-source").addEventListener("change",compare);$("analysis-dest").addEventListener("change",compare);
    document.addEventListener("network-snapshot-updated",e=>{const next=e.detail&&e.detail.snapshot;if(d.snapshot&&runId(next)!==runId(d.snapshot))d.baseline=null;highlight(null);schedule(80);});
    document.addEventListener("network-playback-state",e=>{d.playing=!!(e.detail&&e.detail.playing);if(d.playing){clearTimeout(d.timer);status("stale","");}else schedule(80);});
    document.addEventListener("click",e=>{if(e.target.closest("#next-event"))highlight(null);});
    ["topology-preset","link-cost"].forEach(id=>$(id)?.addEventListener("change",()=>{d.baseline=null;schedule(700);}));
    const languageObserver=new MutationObserver(()=>render());
    languageObserver.observe(document.documentElement,{attributes:true,attributeFilter:["lang"]});
    render();refresh();
  }
  document.addEventListener("DOMContentLoaded",init,{once:true});
})();
