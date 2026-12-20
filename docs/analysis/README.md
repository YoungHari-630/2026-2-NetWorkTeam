# Network Resilience and Performance Analysis (Phase 3, ROLE 2)

`backend/analysis/` turns the OSPF simulator into a quantitative analysis
tool. It adds **no** new simulation behavior: it only reads data the existing
engine already produces (topology, event history, snapshots) and reuses the
existing `connected_components()` and Dijkstra / `build_routing_table()` code.

| File | Content |
| --- | --- |
| `metrics.py` | Feature A: reconvergence performance metrics from the event history |
| `connectivity.py` | Feature B: physical connectivity; routing-view consistency |
| `resilience.py` | Feature C: critical-link ranking; Feature D (optional): one-step recovery priority |
| `recovery_planning.py` | Extension: multi-step recovery plans (static ranking, dynamic greedy, exhaustive search) — see [`recovery-planning.md`](recovery-planning.md) |
| `demo.py` | CLI demo; regenerates [`examples/`](examples/) 01–05 |
| `recovery_planning_demo.py` | Recovery-planning scenarios and benchmark; regenerates examples 07–12 |
| `tests/test_analysis.py` | 42 tests |
| `tests/test_recovery_planning.py` | 33 tests |

All functions are pure: they never modify their input, never touch a running
`OSPFSimulator` or `SimulationService`, do not import FastAPI, and return
JSON-compatible dicts. No new dependency was added.

## 1. Integration interface (for ROLE 1)

```python
from backend.analysis import (
    reconvergence_metrics,               # (event_history, *, current_time=None, partition=None)
    reconvergence_metrics_from_snapshot, # (snapshot)
    connectivity_analysis,               # (topology)
    routing_consistency,                 # (topology, routing_tables)
    critical_link_analysis,              # (topology)
    recovery_priority_analysis,          # (topology)
    all_pairs_shortest_costs,            # (topology)
    pair_count,                          # (router_count)
)
```

| Function | Input | Typical source in `SimulationService` |
| --- | --- | --- |
| `reconvergence_metrics_from_snapshot` | full snapshot **with** history | `service.snapshot()` |
| `reconvergence_metrics` | list of history records | `service.history()["events"]` (extra `step` keys are ignored) |
| `connectivity_analysis` | topology dict | `service.topology()` or `snapshot["topology"]` |
| `routing_consistency` | topology + routing tables | `snapshot["topology"]`, `snapshot["routing_tables"]` |
| `critical_link_analysis` | topology dict | `service.topology()` |
| `recovery_priority_analysis` | topology dict | `service.topology()` |

The topology format is the shared one from `docs/api-contract.md`. An empty
topology `{"routers": [], "links": []}` is accepted (the editor can produce
it); any other malformed topology raises `ValueError` (map it to HTTP 422).

Suggested read-only routes (ROLE 1 decides final paths):

```text
GET /api/analysis/reconvergence   -> reconvergence_metrics_from_snapshot(service.snapshot())
GET /api/analysis/connectivity    -> connectivity_analysis(service.topology())
                                     (+ routing_consistency(...) if useful for the UI)
GET /api/analysis/critical-links  -> critical_link_analysis(service.topology())
GET /api/analysis/recovery        -> recovery_priority_analysis(service.topology())
```

When no simulator exists (empty canvas), the service snapshot has an empty
history and an empty topology; all functions still return valid results
(zero episodes, `connectivity_ratio: null`, no candidates).

Command line:

```bash
python -m backend.analysis.demo
python -m backend.analysis.demo --topology data/topologies/mesh12.json --fail GWJ-JEJ
python -m backend.analysis.demo --write-examples docs/analysis/examples
```

## 2. Feature A — Reconvergence performance metrics

### Episode boundaries

The simulator's own episodes are reused (`docs/ospf/README.md`):

- **Start**: the first physical change record (`link_failure`,
  `link_recovery`, `link_cost_change`) processed while the network is
  converged. Changes processed during the episode extend it. Ignored changes
  (`link_change_ignored`) never open an episode.
- **End**: the `convergence_status_change` record with `converged: true`.
  Its `started_at`, `converged_at`, `duration`, `trigger_event_ids` and
  `partitioned` values are reused unchanged.

Records are assigned to episodes by **history order** (`record_id`), not by
timestamp. This matches the simulator when several events share a virtual
timestamp:

- A change scheduled at the same time `t` as pending receptions is processed
  first (priority 0), so it **extends** the running episode.
- A change processed at time `t` **after** the network converged at `t`
  opens a **new** episode starting at `t`.

`reconvergence_metrics_from_snapshot` also returns
`matches_simulator_episodes`, which checks the derived episodes against
`snapshot["convergence"]["reconvergence_episodes"]` (always true in tests).

### Metrics per episode

| Field | Definition |
| --- | --- |
| `episode_id` | 1-based position of the episode in the history |
| `status`, `complete` | `completed` / `ongoing` (no closing record yet) |
| `started_at`, `converged_at` | virtual times; `converged_at` is `null` if ongoing |
| `duration` | `converged_at - started_at`; `null` if ongoing |
| `elapsed_so_far` | ongoing only: `current_time - started_at` |
| `time_unit` | always `"virtual simulation time units"` |
| `trigger_event_ids`, `topology_changes` | physical changes in the episode |
| `lsa_generations` | LSAs originated (`lsa_generation`) |
| `lsa_transmissions` | LSA copies **sent** on a link (`lsa_transmission`) |
| `lsa_receptions` | LSA copies **received** (`lsa_reception`) |
| `lsdb_updates` | **successful installations** (`lsdb_update`), split into `lsdb_updates_self_originated` and `lsdb_updates_from_flooding` |
| `lsa_rejections` | received but not installed, by reason (`duplicate`, `outdated`) |
| `lsa_drops` | copies lost on a link that was down |
| `spf_calculations` | SPF runs |
| `routers_with_routing_table_changes` | routers whose table **contents** changed at least once |
| `routers_with_net_routing_table_change` | routers whose table at the end differs from the table at the start |
| `convergence_status` | `converged` / `converging` |
| `partitioned_at_convergence` | physical partition when the episode ended (`null` if ongoing; the ongoing episode gets `current_partition` instead) |
| `post_convergence_record_count`, `post_convergence_counts` | records **after** convergence and before the next episode |
| `last_activity_time` | time of the last record attributed to the episode, including post-convergence ones |

Notes:

- Transmission, reception and installation are separate operations and are
  never added together. For flooding: `receptions = lsdb_updates_from_flooding
  + rejections` (plus receptions dropped on arrival, counted in `lsa_drops`).
- An SPF run does not imply a routing change. Routing changes come from the
  `routing_table_update` records, which the simulator emits only when the new
  table content differs from the previous one. In the basic BD failure, 8
  SPF runs happen but only A, B and D change their tables.
- The net change composes all updates of a router per destination (first
  `previous` vs last `current`). With link flapping, routers can change and
  change back: they appear in `routers_with_routing_table_changes` but not
  in `routers_with_net_routing_table_change`.
- **Convergence time is not queue-drain time.** Duplicate LSAs still in
  flight are rejected after convergence. They are reported as
  `post_convergence_*` and do not extend `duration`. In mesh12 after a
  `GWJ-JEJ` failure, `last_activity_time > converged_at`.
- Virtual time is not milliseconds and is not a real OSPF latency. It
  depends on `detection_delay`, `transmission_delay`/`link_delays` and
  `spf_delay` of `SimulationConfig`.

The result also has `episode_count`, `completed_episode_count`,
`has_ongoing_episode` and a `summary` (`total/average/max/min_duration` over
completed episodes, `null` when there is none).

## 3. Feature B — Connectivity

`connectivity_analysis(topology)` uses only **active physical links** and
the existing `connected_components()`.

For N routers and components of sizes n_i:

```text
total_pairs        = N (N - 1) / 2
reachable_pairs    = Σ n_i (n_i - 1) / 2
unreachable_pairs  = total_pairs - reachable_pairs
connectivity_ratio = reachable_pairs / total_pairs     (null when N < 2)
```

Output: `router_count`, `active_link_count`, `inactive_link_count`,
`component_count`, `components` (`component_id`, `size`, `router_ids`),
`partitioned`, `isolated_routers`, the pair counts and `connectivity_ratio`.

Example: routers A–D split into [A, C] and [B, D] gives 6 total, 2
reachable, 4 unreachable, ratio 1/3, 2 components (tested).

### Physical connectivity vs OSPF routing inconsistency

Physical connectivity says which pairs **can** communicate. During
reconvergence, routers may still hold stale information. This is measured
separately by `routing_consistency(topology, routing_tables)` on ordered
pairs (each router owns its table):

- `stale_routes`: a route exists but the destination is physically unreachable.
- `missing_routes`: the destination is reachable but there is no route.
- `routes_over_inactive_links`: the route uses a hop whose link is down.

Example: right after the BD failure (t = 0) the physical ratio is still 1.0,
but A still routes to D over BD, so `consistent` is false. After
convergence it is true.

## 4. Feature C — Critical link analysis

For each **active** link: copy the topology, disable only that link,
recompute components and all-pairs Dijkstra costs, and compare with the
baseline. The input topology is never modified.

| Field | Definition |
| --- | --- |
| `link_id`, `source_router`, `target_router`, `cost` | candidate link |
| `baseline_reachable_pairs` | reachable pairs before the failure |
| `remaining_reachable_pairs` | reachable pairs after the failure |
| `newly_unreachable_pairs` (+ `_pair_list`) | reachable before, unreachable after |
| `comparable_pair_count` | pairs reachable both before and after |
| `pairs_with_cost_increase` | comparable pairs whose cost went up |
| `total_path_cost_increase` | Σ (cost after − cost before) over comparable pairs |
| `average_path_cost_increase` | total / comparable pairs; `null` if no comparable pair |
| `max_path_cost_increase` | `null` if no comparable pair |
| `connectivity_ratio_after_failure` | Feature B ratio after the failure |
| `resulting_component_count` | components after the failure |
| `disconnects_network` | `newly_unreachable_pairs > 0` (the link is a bridge) |
| `rank` | unique position 1..n |
| `impact_rank` | shared by candidates with identical impact (1, 2, 2, 4) |

Unreachable pairs are never given an infinite or sentinel cost; they are
simply excluded from cost sums and averages.

**Ranking rule**

1. `newly_unreachable_pairs`, descending
2. `total_path_cost_increase`, descending
3. `link_id`, ascending (string order) — deterministic tie-break

The ranking does not depend on the order of links in the input (tested by
shuffling mesh12). Pairs that were already unreachable in the baseline are
not counted as "newly" unreachable.

Scope: one link failure at a time. It does not compute every multi-link
failure combination or an optimal network design.

## 5. Feature D (optional) — One-step recovery priority

For each **inactive** link: copy the topology, restore only that link,
and compare with the current state. Fields mirror Feature C:
`newly_reachable_pairs`, `comparable_pair_count`, `pairs_with_cost_reduction`,
`total_path_cost_reduction`, `average_/max_path_cost_reduction`,
`connectivity_ratio_after_recovery`, `resulting_component_count`,
`has_immediate_benefit`, `rank`, `impact_rank`. Every candidate is
returned, including zero-improvement ones.

**Ranking rule**: `newly_reachable_pairs` desc, then
`total_path_cost_reduction` desc, then `link_id` asc.
`recommended_link` is the top candidate, or `null` if no candidate has an
immediate benefit. **No link is ever recovered automatically.**

**Limitations** (also returned in `limitations`):

- One-step marginal recommendation, not an optimal multi-step plan.
- Benefits are not additive. Example (tested): A–B | X | C–D with failed
  links B–X and X–C. Restoring X–C alone gains 2 pairs; after B–X is
  restored, X–C gains 6 pairs.
- A zero-improvement candidate (endpoints already connected and its cost
  not lower than the current shortest path) cannot gain reachability or
  cost benefit from further recoveries alone, because restoring links only
  shortens paths. It can still add redundancy against future failures, or
  become useful after a cost change; this analysis does not measure that.

Multi-step plans under a recovery budget (static ranking, dynamic greedy,
exhaustive search) are covered in [`recovery-planning.md`](recovery-planning.md).

## 6. Examples

[`examples/`](examples/) is generated by `python -m backend.analysis.demo
--write-examples docs/analysis/examples`. A test checks that the files match
a real run.

| File | Content |
| --- | --- |
| `01_basic_connectivity.json` | connectivity of the basic topology |
| `02_basic_critical_links.json` | critical links of the basic topology |
| `03_bd_failure_ongoing_metrics.json` | BD failure: routing inconsistency at t = 0 (physically connected, A still routes over BD), ongoing episode metrics at t = 1 |
| `04_bd_failure_full_analysis.json` | BD failure: metrics, connectivity, critical links, recovery |
| `05_partition_ab_cd_full_analysis.json` | AB + CD failure (partition) and recovery candidates |

Basic topology, BD failure (from example 04):

```text
episode 1 (completed): t=0 -> 3, duration 3 virtual time units
LSA generations 2, transmissions 6, receptions 6, LSDB installations 8 (2 own + 6 flooded)
SPF runs 8, routers with routing-table changes: A, B, D
after the failure: 6/6 pairs reachable, ratio 1.0
critical links: AC (4 pairs lost), AB (3), CD (3)
recovery: BD -> 0 new pairs, total cost reduction 8
```

Critical links of the intact basic topology (example 02): every link has an
alternative route, so ranking is by cost increase: AB (+9), BD (+8),
AC (+4), CD (+1).

## 7. Tests

`python -m pytest tests/test_analysis.py -q` — 42 tests:

- BD failure and BD recovery still behave as before and are measured
- duration and event-count aggregation, delay scaling, post-convergence records
- ongoing and missing episodes, ignored changes, same-timestamp semantics,
  simultaneous failures, flapping (net vs intermediate table change)
- fully connected, partitioned (spec example), isolated, empty and
  single-router topologies; routing view vs physical connectivity
- critical bridge, non-critical links, cost increase without connectivity
  loss, equal-impact links, deterministic ranking, already disconnected
  baseline, null averages, original topology and simulator preservation
- recovery: reconnecting components, cost-only improvement, equally
  beneficial candidates, reconnection over cost, no immediate benefit,
  growing marginal benefit, simulator state preserved
- documented examples match a real run
