"""Versioned prompts for the official Kimi website, used manually."""

import json


PROMPT_VERSION = "manual-v1"


def build_prompt(case_id: str, observation: dict) -> str:
    return f"""You are diagnosing a simulated OSPF network from limited observations.
Analyze only the JSON below. Router advertisements may be stale or inconsistent.
The baseline values are prior router observations, not a physical fault record.
Do not infer that an unverified operator report is true. Do not invent routers,
links, event IDs, or evidence. Cite only the supplied evidence IDs.
If evidence is insufficient, choose INSUFFICIENT_EVIDENCE and request specific
read-only observations. Give concise, verifiable reasons, not private chain of thought.
Uncertainty is a qualitative label, not a calibrated probability.

Return exactly one JSON object with these required keys:
{{
  "case_id": "{case_id}",
  "diagnosis_status": "FAULT_DETECTED | NO_FAULT | INSUFFICIENT_EVIDENCE",
  "fault_type": "NO_FAULT | LINK_FAILURE | MULTIPLE_LINK_FAILURES | LINK_COST_CHANGE | LINK_RECOVERY | NETWORK_PARTITION | LSDB_INCONSISTENCY | UNKNOWN",
  "suspected_router_ids": [],
  "suspected_link_ids": [],
  "alternative_hypotheses": [],
  "evidence_references": [],
  "explanation": "short evidence-based explanation",
  "uncertainty": "low | medium | high",
  "missing_information": [],
  "requested_observations": [],
  "recommended_actions": []
}}
Each requested_observations item must have a kind from lsdb, routing_table,
link_status, path_cost, reachability, recent_events, snapshot; add router_id,
link_id, or destination where needed. Do not request physical topology or ground truth.
Use NO_FAULT with NO_FAULT (or LINK_RECOVERY when supported), and
INSUFFICIENT_EVIDENCE with UNKNOWN.

Frozen observation JSON:
{json.dumps(observation, ensure_ascii=False, indent=2)}
"""


def build_followup(case_id: str, additional: list[dict]) -> str:
    return (
        f"Additional read-only observations for the same diagnosis case {case_id}. "
        "Use these with the original prompt and return the required final JSON. "
        "Do not treat them as physical ground truth.\n"
        + json.dumps({"additional_evidence": additional}, ensure_ascii=False, indent=2)
    )
