"""Automated Method B/C collection through the Kimi Code membership.

The Kimi Code membership key is meant for coding agents, so the model is reached
through the Claude Code CLI pointed at the Kimi Code endpoint (the setup Kimi
documents), not through a direct provider call from the backend. Each call:

* runs in an empty temporary directory with every built-in tool, MCP server,
  slash command and settings file disabled, so the agent cannot read the
  repository, the ground truth or the rest of the simulator state;
* receives only the frozen, blind prompt that the manual workflow already uses;
* is validated and scored by the unchanged ``DiagnosisService``.

Records are stored with ``provider_mode = "kimi_code_agent"`` so they are never
mixed with manual web responses or mock test data. The key is read from the
environment (or a local ``.env``) and is never logged or written to results.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from pydantic import ValidationError

from .evaluation import summarize
from .models import AdditionalRequestBatch, ManualSubmission, ObservationRequest
from .scenarios import DEVELOPMENT_CASES, make_development_case
from .service import DiagnosisError, DiagnosisService
from .store import ExperimentStore


SOURCE = "kimi_code_agent"
DEFAULT_BASE_URL = "https://api.kimi.ai/coding/"
DEFAULT_MODEL = "kimi-for-coding"
# Neutral instruction replacing the agent's coding-assistant system prompt.
SYSTEM_PROMPT = (
    "You are a network diagnosis assistant. You have no tools. Answer using only "
    "the information in the user's message and reply with exactly one JSON object."
)
# Used only when Method B produced no valid read-only request, so Method C can
# still run. Records which path was taken; neither kind reveals ground truth.
FALLBACK_REQUESTS = [{"kind": "recent_events"}, {"kind": "snapshot"}]
KIMI_ENV_KEYS = ("KIMI_CODE_API_KEY", "KIMI_CODE_BASE_URL", "KIMI_CODE_MODEL", "CLAUDE_CODE_EXE")


class AgentError(RuntimeError):
    """The agent did not return a usable text reply (process, timeout, API error)."""


@dataclass
class AgentReply:
    text: str
    seconds: float
    model: str


AgentClient = Callable[[str], AgentReply]


def load_env_file(path: Path) -> dict[str, str]:
    """Minimal KEY=VALUE reader for a local, git-ignored .env file."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def resolve_claude_exe(explicit: str | None = None) -> str:
    if explicit:
        return explicit
    found = shutil.which("claude")
    if not found:
        raise AgentError("Claude Code CLI not found. Install it with: npm install -g @anthropic-ai/claude-code")
    path = Path(found)
    if path.suffix.lower() in {".cmd", ".ps1", ""}:
        # npm installs a shell shim; call the packaged executable directly so
        # arguments are not re-parsed by cmd.exe.
        exe = path.parent / "node_modules/@anthropic-ai/claude-code/bin/claude.exe"
        if exe.is_file():
            return str(exe)
    return found


@dataclass
class KimiCodeAgentClient:
    api_key: str
    base_url: str = DEFAULT_BASE_URL
    model: str = DEFAULT_MODEL
    claude_exe: str | None = None
    timeout_seconds: float = 300.0

    @classmethod
    def from_env(cls, env_file: Path | None = None, **overrides) -> "KimiCodeAgentClient":
        values = load_env_file(env_file) if env_file else {}
        values.update({key: os.environ[key] for key in KIMI_ENV_KEYS if os.environ.get(key)})
        if not values.get("KIMI_CODE_API_KEY"):
            raise AgentError("KIMI_CODE_API_KEY is not set (environment or .env).")
        config = {
            "api_key": values["KIMI_CODE_API_KEY"],
            "base_url": values.get("KIMI_CODE_BASE_URL") or DEFAULT_BASE_URL,
            "model": values.get("KIMI_CODE_MODEL") or DEFAULT_MODEL,
            "claude_exe": values.get("CLAUDE_CODE_EXE") or None,
        }
        config.update({key: value for key, value in overrides.items() if value is not None})
        return cls(**config)

    def command(self) -> list[str]:
        return [
            resolve_claude_exe(self.claude_exe), "-p", "--output-format", "json",
            "--model", self.model, "--tools", "", "--strict-mcp-config",
            "--setting-sources", "", "--disable-slash-commands",
            "--no-session-persistence", "--system-prompt", SYSTEM_PROMPT,
        ]

    def environment(self) -> dict[str, str]:
        env = {key: value for key, value in os.environ.items()
               if not key.startswith(("ANTHROPIC_", "CLAUDE_CODE_")) and key not in KIMI_ENV_KEYS}
        env.update({
            "ANTHROPIC_BASE_URL": self.base_url, "ANTHROPIC_API_KEY": self.api_key,
            "ANTHROPIC_MODEL": self.model, "ANTHROPIC_DEFAULT_OPUS_MODEL": self.model,
            "ANTHROPIC_DEFAULT_SONNET_MODEL": self.model, "ANTHROPIC_DEFAULT_HAIKU_MODEL": self.model,
            "ANTHROPIC_DEFAULT_FABLE_MODEL": self.model, "CLAUDE_CODE_SUBAGENT_MODEL": self.model,
            "DISABLE_TELEMETRY": "1", "DISABLE_AUTOUPDATER": "1",
            # Fail fast on auth/quota errors instead of ten exponential retries.
            "CLAUDE_CODE_MAX_RETRIES": "2",
        })
        return env

    def __call__(self, prompt: str) -> AgentReply:
        started = time.perf_counter()
        with tempfile.TemporaryDirectory(prefix="kimi-diag-") as workdir:
            try:
                completed = subprocess.run(
                    self.command(), input=prompt, capture_output=True, text=True,
                    encoding="utf-8", errors="replace", cwd=workdir,
                    env=self.environment(), timeout=self.timeout_seconds,
                )
            except subprocess.TimeoutExpired as error:
                raise AgentError(f"Agent timed out after {self.timeout_seconds:.0f}s") from error
        seconds = time.perf_counter() - started
        return AgentReply(parse_cli_output(completed.returncode, completed.stdout, completed.stderr,
                                           self.api_key), seconds, self.model)


def _redact(text: str, secret: str) -> str:
    return text.replace(secret, "***") if secret else text


def parse_cli_output(returncode: int, stdout: str, stderr: str, secret: str = "") -> str:
    """Return the agent's final text from ``--output-format json`` output."""
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        detail = _redact((stderr or stdout).strip(), secret)[:500]
        raise AgentError(f"Agent exited with code {returncode}: {detail}") from None
    if returncode != 0 or payload.get("is_error") or payload.get("subtype") != "success":
        detail = _redact(str(payload.get("result") or stderr or payload.get("subtype")), secret)[:500]
        raise AgentError(f"Agent error: {detail}")
    return str(payload.get("result", ""))


@dataclass
class CaseOutcome:
    case: str
    session_id: str | None = None
    steps: list[dict] = field(default_factory=list)

    def log(self, **entry) -> None:
        self.steps.append(entry)


def _submit(service: DiagnosisService, session_id: str, method: str, reply: AgentReply,
            total_seconds: float) -> tuple[dict | None, str | None]:
    submission = ManualSubmission(
        method=method, source=SOURCE, raw_response=reply.text or "{}",
        model_name=reply.model, response_time_seconds=round(reply.seconds, 3),
        total_time_seconds=round(total_seconds, 3),
    )
    try:
        return service.submit(session_id, submission), None
    except DiagnosisError as error:
        return None, error.category


def _requests_from(result: dict | None) -> list[dict]:
    if not result:
        return []
    return [row for row in result["experiment"]["parsed_response"]["requested_observations"]][:5]


def run_case(service: DiagnosisService, client: AgentClient, case: str) -> CaseOutcome:
    """Run Method A (rule), B (initial prompt) and C (one additional round) for one case."""
    outcome = CaseOutcome(case)
    capture, level, report = make_development_case(case)
    session = service.create(capture, level, report)
    session_id = outcome.session_id = session["session_id"]
    started = time.perf_counter()

    try:
        reply_b = client(session["prompt"])
    except AgentError as error:
        outcome.log(method="B", agent_error=str(error))
        return outcome
    result_b, error_b = _submit(service, session_id, "B", reply_b, time.perf_counter() - started)
    outcome.log(method="B", seconds=round(reply_b.seconds, 3), validation_error=error_b)

    requested = _requests_from(result_b)
    origin = "model_requested"
    try:
        batch = AdditionalRequestBatch(requests=[ObservationRequest(**row) for row in requested])
        additional = service.additional(session_id, batch)
    except (ValidationError, DiagnosisError, TypeError):
        origin = "fallback_default"
        batch = AdditionalRequestBatch(requests=[ObservationRequest(**row) for row in FALLBACK_REQUESTS])
        additional = service.additional(session_id, batch)

    prompt_c = (
        f"{session['prompt']}\n\nYour previous JSON response was:\n{reply_b.text}\n\n"
        f"{additional['followup_prompt']}"
    )
    try:
        reply_c = client(prompt_c)
    except AgentError as error:
        outcome.log(method="C", additional_origin=origin, agent_error=str(error))
        return outcome
    _, error_c = _submit(service, session_id, "C", reply_c, time.perf_counter() - started)
    outcome.log(method="C", seconds=round(reply_c.seconds, 3), validation_error=error_c,
                additional_origin=origin, additional_count=additional["additional_observation_count"])
    return outcome


def run_evaluation(client: AgentClient, output_dir: Path, cases: list[str] | None = None,
                   delay_seconds: float = 0.0, model_label: str = DEFAULT_MODEL) -> dict:
    cases = cases or list(DEVELOPMENT_CASES)
    unknown = sorted(set(cases) - set(DEVELOPMENT_CASES))
    if unknown:
        raise KeyError(f"Unknown case(s): {', '.join(unknown)}")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = Path(output_dir) / stamp
    run_dir.mkdir(parents=True, exist_ok=False)
    service = DiagnosisService(ExperimentStore(run_dir / "experiments.sqlite3"))

    outcomes = []
    for index, case in enumerate(cases):
        if index and delay_seconds:
            time.sleep(delay_seconds)
        outcomes.append(run_case(service, client, case))

    records = service.store.list()
    completed = {row["session_id"] for row in records if row["method"] in {"B", "C"}}
    summary = summarize([row for row in records if row["session_id"] in completed])
    agent_errors = sum("agent_error" in step for item in outcomes for step in item.steps)
    meta = {
        "run_id": stamp, "source": SOURCE, "provider_mode": SOURCE, "model": model_label,
        "access_path": "Claude Code CLI (tools disabled, empty workdir) -> Kimi Code endpoint",
        "cases": cases, "case_set": "backend.diagnosis.scenarios.DEVELOPMENT_CASES",
        "agent_errors": agent_errors,
        "note": "Real Kimi responses collected automatically. Method A is the rule baseline. "
                "Natural-language evidence still requires manual review.",
    }
    (run_dir / "run_log.json").write_text(json.dumps(
        {"meta": meta, "cases": [item.__dict__ for item in outcomes]}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    (run_dir / "records.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "summary.json").write_text(json.dumps({"meta": meta, **summary}, ensure_ascii=False, indent=2),
                                          encoding="utf-8")
    return {"run_dir": str(run_dir), "meta": meta, "summary": summary,
            "cases": [item.__dict__ for item in outcomes]}
