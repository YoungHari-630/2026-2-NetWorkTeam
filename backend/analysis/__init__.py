"""Quantitative network performance and resilience analysis (Phase 3).

Every function in this package is a *pure* analysis function: it reads an
explicit topology, event history or snapshot, never modifies its inputs, and
returns JSON-compatible data. Nothing here depends on FastAPI, the frontend or
a live :class:`~backend.simulation.service.SimulationService`; the API layer
only has to pass in data it already has (``snapshot["topology"]``,
``snapshot["event_history"]``, ...).

See ``docs/analysis/README.md`` for metric definitions, ranking rules and
known limitations.
"""

from backend.analysis.connectivity import (
    connectivity_analysis,
    pair_count,
    routing_consistency,
)
from backend.analysis.metrics import (
    TIME_UNIT,
    reconvergence_metrics,
    reconvergence_metrics_from_snapshot,
)
from backend.analysis.recovery_planning import (
    compare_recovery_strategies,
    dynamic_greedy_plan,
    evaluate_recovery_plan,
    exhaustive_search_plan,
    static_ranking_plan,
)
from backend.analysis.resilience import (
    all_pairs_shortest_costs,
    critical_link_analysis,
    recovery_priority_analysis,
)

__all__ = [
    "TIME_UNIT",
    "all_pairs_shortest_costs",
    "compare_recovery_strategies",
    "connectivity_analysis",
    "critical_link_analysis",
    "dynamic_greedy_plan",
    "evaluate_recovery_plan",
    "exhaustive_search_plan",
    "pair_count",
    "reconvergence_metrics",
    "reconvergence_metrics_from_snapshot",
    "recovery_priority_analysis",
    "routing_consistency",
    "static_ranking_plan",
]
