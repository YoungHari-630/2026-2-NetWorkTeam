"""ROLE 5 contract tests for the ROLE 4 manual-diagnosis JSON boundary."""
import pytest
from pydantic import ValidationError

from backend.diagnosis.models import (
    AdditionalRequestBatch,
    DiagnosisResponse,
    ManualSubmission,
    ObservationRequest,
    SessionRequest,
)


def valid_response(**updates):
    data = {
        "case_id": "opaque-session-token",
        "diagnosis_status": "INSUFFICIENT_EVIDENCE",
        "fault_type": "UNKNOWN",
        "suspected_router_ids": [],
        "suspected_link_ids": [],
        "alternative_hypotheses": [],
        "evidence_references": [],
        "explanation": "The supplied observations do not uniquely identify a cause.",
        "uncertainty": "high",
        "missing_information": ["A second endpoint report"],
        "requested_observations": [],
        "recommended_actions": ["Request a read-only LSDB observation."],
    }
    data.update(updates)
    return data


def test_valid_abstention_and_no_fault_contracts_are_accepted():
    abstention = DiagnosisResponse.model_validate(valid_response())
    assert abstention.diagnosis_status == "INSUFFICIENT_EVIDENCE"

    no_fault = DiagnosisResponse.model_validate(valid_response(
        diagnosis_status="NO_FAULT", fault_type="NO_FAULT",
        missing_information=[], recommended_actions=["Continue monitoring."]))
    assert no_fault.fault_type == "NO_FAULT"


@pytest.mark.parametrize(("status", "fault_type"), [
    ("NO_FAULT", "LINK_FAILURE"),
    ("INSUFFICIENT_EVIDENCE", "NETWORK_PARTITION"),
    ("FAULT_DETECTED", "UNKNOWN"),
    ("FAULT_DETECTED", "NO_FAULT"),
])
def test_inconsistent_status_and_fault_type_pairs_are_rejected(status, fault_type):
    with pytest.raises(ValidationError):
        DiagnosisResponse.model_validate(valid_response(
            diagnosis_status=status, fault_type=fault_type))


def test_extra_unrecognised_response_fields_are_rejected():
    with pytest.raises(ValidationError):
        DiagnosisResponse.model_validate(valid_response(private_ground_truth="BD failed"))


@pytest.mark.parametrize("observation_request", [
    {"kind": "lsdb"},
    {"kind": "path_cost", "router_id": "A"},
    {"kind": "reachability", "destination": "D"},
    {"kind": "link_status"},
])
def test_additional_observation_requires_kind_specific_ids(observation_request):
    with pytest.raises(ValidationError):
        ObservationRequest.model_validate(observation_request)


def test_additional_observation_batch_limits_and_rejects_unknown_fields():
    valid = AdditionalRequestBatch(requests=[
        {"kind": "lsdb", "router_id": "A"},
        {"kind": "link_status", "link_id": "AB"},
    ])
    assert len(valid.requests) == 2
    with pytest.raises(ValidationError):
        AdditionalRequestBatch(requests=[])
    with pytest.raises(ValidationError):
        AdditionalRequestBatch(requests=[{"kind": "snapshot"}] * 6)
    with pytest.raises(ValidationError):
        AdditionalRequestBatch.model_validate({"requests": [{"kind": "snapshot"}],
                                               "include_physical_topology": True})


def test_session_level_and_mock_provenance_contract():
    assert SessionRequest().level == 2
    with pytest.raises(ValidationError):
        SessionRequest(level=4)
    mock = ManualSubmission(method="B", source="mock_test",
                            raw_response="{}", model_name="QA fixture")
    assert mock.source == "mock_test"
    assert ManualSubmission(method="B", raw_response="{}", model_name="Kimi").source == "manual_kimi"
    with pytest.raises(ValidationError):
        ManualSubmission(method="B", source="fake_provider",
                         raw_response="{}", model_name="QA fixture")
