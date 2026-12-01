"""Manual ROLE 4 flow, answer separation, and evaluation safeguards."""

import json

import pytest
from fastapi.testclient import TestClient

from backend.diagnosis.evaluation import evaluate
from backend.diagnosis.models import AdditionalRequestBatch, DiagnosisResponse, ManualSubmission
from backend.diagnosis.scenarios import DEVELOPMENT_CASES, make_development_case
from backend.diagnosis.service import DiagnosisError, DiagnosisService
from backend.diagnosis.store import ExperimentStore
from backend import main as main_module
from backend.main import app, simulation
from backend.simulation.service import SimulationService


@pytest.fixture
def diagnosis(tmp_path):
    return DiagnosisService(ExperimentStore(tmp_path / "experiments.sqlite3"))


def response(session, **updates):
    data = {
        "case_id": session["session_id"], "diagnosis_status": "INSUFFICIENT_EVIDENCE",
        "fault_type": "UNKNOWN", "suspected_router_ids": [], "suspected_link_ids": [],
        "alternative_hypotheses": [], "evidence_references": [],
        "explanation": "The released evidence does not localize the fault.",
        "uncertainty": "high", "missing_information": ["Endpoint LSDB"],
        "requested_observations": [], "recommended_actions": ["Request LSDB."],
    }
    data.update(updates)
    return json.dumps(data)


def submit(diagnosis, session, raw, method="B", source="manual_kimi"):
    return diagnosis.submit(session["session_id"], ManualSubmission(
        method=method, source=source, raw_response=raw, model_name="test fixture"))


@pytest.mark.parametrize("level", [1, 2, 3])
def test_observation_filter_and_ground_truth_separation(diagnosis, level):
    sim = SimulationService()
    sim.change_link("BD", "fail")
    sim.run()
    session = diagnosis.create(sim.diagnosis_capture(), level)
    observation = session["observation"]
    text = json.dumps(observation)
    assert "link_failure" not in text and "new_state" not in text
    assert "description" not in text and "ground_truth" not in text
    assert "topology" not in text and "case_id" not in text
    assert "link_failure" not in session["prompt"]
    if level == 1:
        assert "reported_active" in text  # Router-reported evidence is deliberate at full level.
    else:
        assert "reported_active" not in text and "link_report" not in text
    if level == 3:
        assert observation["stale_sample"] and observation["sampled_router_ids"] == ["A"]


def test_session_and_additional_queries_stay_at_frozen_step(diagnosis):
    sim = SimulationService()
    sim.change_link("BD", "fail")
    sim.run()
    session = diagnosis.create(sim.diagnosis_capture(), 2)
    frozen = session["step"]
    sim.change_link("BD", "recover")
    sim.run()
    batch = AdditionalRequestBatch(requests=[{"kind": "link_status", "link_id": "BD"}])
    extra = diagnosis.additional(session["session_id"], batch)
    assert extra["captured_step"] == frozen
    assert {row["reported_active"] for row in extra["additional_evidence"][0]["reports"]} == {False}
    assert session["observation"] == diagnosis.get(session["session_id"])["observation"]
    assert session["simulation_run_id"] == diagnosis.get(session["session_id"])["simulation_run_id"]


def test_rule_based_uses_observations_and_can_abstain(diagnosis):
    normal = diagnosis.create(SimulationService().diagnosis_capture(), 1)
    assert normal["rule_result"]["diagnosis_status"] == "NO_FAULT"
    failed, level, _ = make_development_case("single_link")
    full = diagnosis.create(failed, level)
    assert full["rule_result"]["fault_type"] == "LINK_FAILURE"
    assert full["rule_result"]["suspected_link_ids"] == ["R1-R2"]
    limited = diagnosis.create(failed, 3)
    assert limited["rule_result"]["diagnosis_status"] == "INSUFFICIENT_EVIDENCE"
    false_capture, false_level, report = make_development_case("false_report")
    false = diagnosis.create(false_capture, false_level, report)
    assert false["rule_result"]["diagnosis_status"] == "NO_FAULT"
    assert "unverified_human_report" in json.dumps(false["observation"])


@pytest.mark.parametrize("name,expected", [
    ("cost_change", "LINK_COST_CHANGE"),
    ("recovery", "LINK_RECOVERY"),
    ("partition", "NETWORK_PARTITION"),
])
def test_rule_based_handles_cost_recovery_and_partition(diagnosis, name, expected):
    capture, level, report = make_development_case(name)
    session = diagnosis.create(capture, level, report)
    assert session["rule_result"]["fault_type"] == expected
    assert expected not in session["observation"].keys()


def test_manual_response_validation_categories(diagnosis):
    session = diagnosis.create(SimulationService().diagnosis_capture(), 2)
    cases = [
        ("{bad", "format_error"),
        (json.dumps({"case_id": session["session_id"]}), "format_error"),
        (response(session, case_id="wrong"), "case_mismatch"),
        (response(session, suspected_link_ids=["NONEXISTENT"]), "hallucination"),
        (response(session, suspected_router_ids=["NONEXISTENT"]), "hallucination"),
        (response(session, evidence_references=["EV9999"]), "evidence_error"),
        (response(session, requested_observations=[{"kind": "lsdb", "router_id": "NONEXISTENT"}]), "invalid_request"),
    ]
    for raw, category in cases[:4]:
        with pytest.raises(DiagnosisError) as error:
            submit(diagnosis, session, raw)
        assert error.value.category == category
    # The submission budget is per session, including invalid attempts.
    for raw, category in cases[4:]:
        other = diagnosis.create(SimulationService().diagnosis_capture(), 2)
        raw = raw.replace(session["session_id"], other["session_id"])
        with pytest.raises(DiagnosisError) as error:
            submit(diagnosis, other, raw)
        assert error.value.category == category


def test_abstention_and_manual_export(diagnosis):
    capture, level, _ = make_development_case("incomplete")
    session = diagnosis.create(capture, level)
    assert diagnosis.store.list(session["session_id"])[0]["method"] == "A"
    with pytest.raises(DiagnosisError):
        diagnosis.export(session["session_id"])
    result = submit(diagnosis, session, response(session))
    assert result["experiment"]["provider_mode"] == "manual_web_unverified"
    assert result["experiment"]["evaluation"]["abstention_appropriateness"]
    assert result["experiment"]["evaluation"]["response_time_seconds"] is None
    exported = diagnosis.export(session["session_id"])
    assert [row["method"] for row in exported] == ["A", "B"]
    assert exported[1]["raw_response"] and exported[1]["ground_truth"]


def test_mock_trials_are_labelled_and_separate_from_manual_metrics(diagnosis):
    first = diagnosis.create(SimulationService().diagnosis_capture(), 1)
    submit(diagnosis, first, response(first), source="mock_test")
    second = diagnosis.create(SimulationService().diagnosis_capture(), 1)
    submit(diagnosis, second, response(second), source="manual_kimi")
    rows = diagnosis.export_completed()
    assert {row["provider_mode"] for row in rows if row["method"] == "B"} == {
        "mock_test", "manual_web_unverified"}
    summary = diagnosis.summary()
    assert "B:mock_test" in summary["methods"]
    assert "B:manual_web_unverified" in summary["methods"]
    assert summary["methods"]["B:mock_test"]["metrics"]["false_positive_rate"]["denominator"] == 1


def test_additional_request_validation_budget_and_method_c(diagnosis):
    session = diagnosis.create(SimulationService().diagnosis_capture(), 2)
    with pytest.raises(DiagnosisError):
        submit(diagnosis, session, response(session), method="C")
    with pytest.raises(DiagnosisError) as error:
        diagnosis.additional(session["session_id"], AdditionalRequestBatch(
            requests=[{"kind": "link_status", "link_id": "BAD"}]))
    assert error.value.category == "invalid_request"
    batch = AdditionalRequestBatch(requests=[{"kind": "lsdb", "router_id": "A"},
                                             {"kind": "path_cost", "router_id": "A", "destination": "D"}])
    for _ in range(3):
        result = diagnosis.additional(session["session_id"], batch)
    assert result["additional_observation_count"] == 6
    assert "physical" not in json.dumps(result["additional_evidence"])
    with pytest.raises(DiagnosisError) as error:
        diagnosis.additional(session["session_id"], batch)
    assert error.value.category == "query_limit"
    with pytest.raises(DiagnosisError):
        submit(diagnosis, session, response(session), method="B")
    result = submit(diagnosis, session, response(session), method="C")
    assert result["experiment"]["additional_observation_count"] == 6


def test_multi_fault_precision_recall_and_f1(diagnosis):
    capture, level, _ = make_development_case("multiple_links")
    session = diagnosis.create(capture, level)
    truth = diagnosis._sessions[session["session_id"]]["ground_truth"]
    assert len(truth["link_ids"]) == 2
    parsed = DiagnosisResponse.model_validate(json.loads(response(
        session, diagnosis_status="FAULT_DETECTED", fault_type="MULTIPLE_LINK_FAILURES",
        suspected_link_ids=[truth["link_ids"][0]], missing_information=[])))
    assessment = evaluate(parsed, truth, session["observation"], session["observation"]["evidence"], 0, None, None)
    assert assessment["localization_precision"] == 1
    assert assessment["localization_recall"] == 0.5
    assert assessment["localization_f1"] == pytest.approx(2 / 3)
    assert not assessment["fault_localization_accuracy"]


def test_development_cases_use_all_real_topologies_without_leaking_names(diagnosis):
    assert len(DEVELOPMENT_CASES) == 10
    for name in DEVELOPMENT_CASES:
        capture, level, report = make_development_case(name)
        session = diagnosis.create(capture, level, report)
        assert capture["snapshot"]["simulation_ready"]
        assert "development_case_id" not in session["prompt"]
        assert '"scenario_name"' not in session["prompt"]
        assert session["observation"]["router_ids"]


def test_http_manual_mode_and_exports(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, "diagnosis", DiagnosisService(ExperimentStore(tmp_path / "http.sqlite3")))
    with TestClient(app) as client:
        simulation.select("basic")
        config = client.get("/api/diagnosis/config").json()
        assert config["mode"] == "manual_web" and config["api_enabled"] is False
        session_response = client.post("/api/diagnosis/sessions", json={"level": 2})
        assert session_response.status_code == 200
        session = session_response.json()
        assert client.get(f"/api/diagnosis/sessions/{session['session_id']}").status_code == 200
        assert client.get(f"/api/diagnosis/sessions/{session['session_id']}/export").status_code == 422
        submitted = client.post(f"/api/diagnosis/sessions/{session['session_id']}/responses",
                                json={"method": "B", "source": "mock_test",
                                      "raw_response": response(session), "model_name": "development fixture"})
        assert submitted.status_code == 200
        assert client.get(f"/api/diagnosis/sessions/{session['session_id']}/export?format=csv").status_code == 200
        assert len(client.get(f"/api/diagnosis/sessions/{session['session_id']}/export").json()["experiments"]) == 2
        summary = client.get(f"/api/diagnosis/sessions/{session['session_id']}/summary").json()
        assert summary["methods"]["B:mock_test"]["valid_trials"] == 1
        assert client.get("/api/diagnosis/experiments/summary").json()["methods"]["A"]["trials"] == 1
        assert len(client.get("/api/diagnosis/experiments/export").json()["experiments"]) == 2
