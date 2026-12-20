"""Automated Kimi Code agent collection, tested with fake agents (no network)."""

import json
import re

import pytest

from backend.diagnosis import agent_eval
from backend.diagnosis.agent_eval import (
    AgentError, AgentReply, KimiCodeAgentClient, parse_cli_output, run_case, run_evaluation,
)
from backend.diagnosis.models import ManualSubmission
from backend.diagnosis.service import DiagnosisService
from backend.diagnosis.store import ExperimentStore


def _response(prompt: str, requested=None) -> str:
    case_id = re.search(r'"case_id": "([0-9a-f]{32})"', prompt).group(1)
    return json.dumps({
        "case_id": case_id, "diagnosis_status": "INSUFFICIENT_EVIDENCE", "fault_type": "UNKNOWN",
        "suspected_router_ids": [], "suspected_link_ids": [], "alternative_hypotheses": [],
        "evidence_references": [], "explanation": "fake agent", "uncertainty": "high",
        "missing_information": [], "requested_observations": requested or [],
        "recommended_actions": [],
    })


class FakeAgent:
    def __init__(self, first=None, fail_on=None):
        self.prompts = []
        self.first = first
        self.fail_on = fail_on

    def __call__(self, prompt):
        self.prompts.append(prompt)
        if self.fail_on == len(self.prompts):
            raise AgentError("simulated failure")
        if len(self.prompts) == 1 and self.first is not None:
            return AgentReply(self.first, 0.5, "fake-model")
        requested = [{"kind": "snapshot"}] if len(self.prompts) == 1 else []
        return AgentReply(_response(prompt, requested), 0.5, "fake-model")


@pytest.fixture
def service(tmp_path):
    return DiagnosisService(ExperimentStore(tmp_path / "exp.sqlite3"))


def test_submission_accepts_agent_source():
    assert ManualSubmission(method="B", source="kimi_code_agent", raw_response="{}",
                            model_name="m").source == "kimi_code_agent"


def test_run_case_records_a_b_c_with_agent_provenance(service):
    agent = FakeAgent()
    outcome = run_case(service, agent, "single_link")
    rows = service.store.list(outcome.session_id)
    assert [row["method"] for row in rows] == ["A", "B", "C"]
    assert {row["provider_mode"] for row in rows[1:]} == {"kimi_code_agent"}
    assert all(row["error_status"] is None for row in rows)
    assert outcome.steps[1]["additional_origin"] == "model_requested"
    # Method B sees exactly the frozen blind prompt; Method C adds only the follow-up.
    session = service.get(outcome.session_id)
    assert agent.prompts[0] == session["prompt"]
    assert agent.prompts[1].startswith(session["prompt"])
    assert "Additional read-only observations" in agent.prompts[1]
    for prompt in agent.prompts:
        assert "ground_truth" not in prompt


def test_invalid_b_is_recorded_and_c_uses_fallback(service):
    outcome = run_case(service, FakeAgent(first="not json"), "partition")
    rows = service.store.list(outcome.session_id)
    assert [(row["method"], row["error_status"]) for row in rows] == [
        ("A", None), ("B", "format_error"), ("C", None)]
    assert outcome.steps[1]["additional_origin"] == "fallback_default"


def test_agent_failure_is_logged_without_fake_records(service):
    outcome = run_case(service, FakeAgent(fail_on=1), "normal")
    assert [row["method"] for row in service.store.list(outcome.session_id)] == ["A"]
    assert outcome.steps == [{"method": "B", "agent_error": "simulated failure"}]


def test_run_evaluation_writes_results_without_secret(tmp_path):
    result = run_evaluation(FakeAgent(), tmp_path, ["single_link"], model_label="fake-model")
    run_dir = tmp_path / result["meta"]["run_id"]
    for name in ("summary.json", "records.json", "run_log.json"):
        assert (run_dir / name).is_file()
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    assert set(summary["methods"]) == {"A", "B:kimi_code_agent", "C:kimi_code_agent"}
    assert summary["meta"]["provider_mode"] == "kimi_code_agent"


def test_unknown_case_rejected(tmp_path):
    with pytest.raises(KeyError):
        run_evaluation(FakeAgent(), tmp_path, ["nope"])


def test_parse_cli_output_success_and_errors():
    ok = json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "{}"})
    assert parse_cli_output(0, ok, "") == "{}"
    bad = json.dumps({"type": "result", "subtype": "success", "is_error": True, "result": "401 sk-secret"})
    with pytest.raises(AgentError) as error:
        parse_cli_output(1, bad, "", "sk-secret")
    assert "sk-secret" not in str(error.value)
    with pytest.raises(AgentError):
        parse_cli_output(1, "garbage", "boom")


def test_client_isolation_and_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "real-anthropic-key")
    monkeypatch.setenv("CLAUDE_CODE_ENTRYPOINT", "x")
    client = KimiCodeAgentClient(api_key="kimi-key", claude_exe="claude.exe")
    command = client.command()
    assert command[command.index("--tools") + 1] == ""
    assert command[command.index("--setting-sources") + 1] == ""
    assert "--strict-mcp-config" in command and "--no-session-persistence" in command
    env = client.environment()
    assert env["ANTHROPIC_API_KEY"] == "kimi-key"
    assert env["ANTHROPIC_BASE_URL"] == agent_eval.DEFAULT_BASE_URL
    assert "CLAUDE_CODE_ENTRYPOINT" not in env


def test_from_env_reads_env_file_and_requires_key(monkeypatch, tmp_path):
    for key in agent_eval.KIMI_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    env_file = tmp_path / ".env"
    with pytest.raises(AgentError):
        KimiCodeAgentClient.from_env(env_file)
    env_file.write_text('KIMI_CODE_API_KEY="abc"\nKIMI_CODE_MODEL=k3.1-pro\n', encoding="utf-8")
    client = KimiCodeAgentClient.from_env(env_file, model=None)
    assert (client.api_key, client.model) == ("abc", "k3.1-pro")


def test_prompt_v2_states_request_constraints(service):
    from backend.diagnosis.prompt_builder import PROMPT_VERSION, build_followup
    session = service.create(*__import__("backend.diagnosis.scenarios", fromlist=["x"]).make_development_case("normal"))
    assert PROMPT_VERSION == "manual-v2" and session["prompt_version"] == "manual-v2"
    assert "at most 5 items" in session["prompt"]
    assert "both router_id and destination" in session["prompt"]
    assert "at most 5 items" in build_followup("x", [])
