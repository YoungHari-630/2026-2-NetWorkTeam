"""Strict public JSON contracts for manual and agent-collected diagnosis."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


Status = Literal["FAULT_DETECTED", "NO_FAULT", "INSUFFICIENT_EVIDENCE"]
FaultType = Literal[
    "NO_FAULT", "LINK_FAILURE", "MULTIPLE_LINK_FAILURES", "LINK_COST_CHANGE",
    "LINK_RECOVERY", "NETWORK_PARTITION", "LSDB_INCONSISTENCY", "UNKNOWN",
]


class ObservationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["lsdb", "routing_table", "link_status", "path_cost", "reachability", "recent_events", "snapshot"]
    router_id: str | None = None
    link_id: str | None = None
    destination: str | None = None

    @model_validator(mode="after")
    def required_identifiers(self):
        if self.kind in {"lsdb", "routing_table", "path_cost", "reachability"} and not self.router_id:
            raise ValueError("router_id is required for this observation")
        if self.kind in {"path_cost", "reachability"} and not self.destination:
            raise ValueError("destination is required for this observation")
        if self.kind == "link_status" and not self.link_id:
            raise ValueError("link_id is required for link_status")
        return self


class AdditionalRequestBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    requests: list[ObservationRequest] = Field(min_length=1, max_length=5)


class SessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    level: Literal[1, 2, 3] = 2


class DiagnosisResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str = Field(min_length=1)
    diagnosis_status: Status
    fault_type: FaultType
    suspected_router_ids: list[str]
    suspected_link_ids: list[str]
    alternative_hypotheses: list[str]
    evidence_references: list[str]
    explanation: str = Field(min_length=1)
    uncertainty: str | float
    missing_information: list[str]
    requested_observations: list[ObservationRequest]
    recommended_actions: list[str]

    @model_validator(mode="after")
    def consistent_status(self):
        if self.diagnosis_status == "NO_FAULT" and self.fault_type not in {"NO_FAULT", "LINK_RECOVERY"}:
            raise ValueError("NO_FAULT requires NO_FAULT or LINK_RECOVERY fault_type")
        if self.diagnosis_status == "INSUFFICIENT_EVIDENCE" and self.fault_type != "UNKNOWN":
            raise ValueError("INSUFFICIENT_EVIDENCE requires UNKNOWN fault_type")
        if self.diagnosis_status == "FAULT_DETECTED" and self.fault_type in {"NO_FAULT", "UNKNOWN"}:
            raise ValueError("FAULT_DETECTED requires a specific fault_type")
        return self


class ManualSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid")
    method: Literal["B", "C"]
    source: Literal["manual_kimi", "mock_test", "kimi_code_agent"] = "manual_kimi"
    raw_response: str = Field(min_length=2, max_length=100_000)
    model_name: str = Field(min_length=1, max_length=100)
    response_time_seconds: float | None = Field(default=None, ge=0)
    total_time_seconds: float | None = Field(default=None, ge=0)
