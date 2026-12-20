"""Frozen manual-diagnosis sessions, validation, and experiment recording."""

from __future__ import annotations

import json
from copy import deepcopy
from datetime import datetime, timezone
from threading import RLock
from uuid import uuid4

from pydantic import ValidationError

from .evaluation import derive_truth, evaluate, summarize
from .models import AdditionalRequestBatch, DiagnosisResponse, ManualSubmission
from .observation import build_additional, build_initial
from .prompt_builder import PROMPT_VERSION, build_followup, build_prompt
from .rule_based import diagnose
from .store import ExperimentStore


# Stored provenance label for each submission source. Only "kimi_code_agent"
# records were returned programmatically by Kimi; manual records are pasted by
# a person and cannot be authenticated by the program.
PROVIDER_MODES = {
    "manual_kimi": "manual_web_unverified",
    "mock_test": "mock_test",
    "kimi_code_agent": "kimi_code_agent",
}


class DiagnosisError(ValueError):
    def __init__(self, category: str, detail: str):
        super().__init__(detail)
        self.category = category


class DiagnosisService:
    MAX_ROUNDS = 3
    MAX_REQUESTS = 10
    MAX_SUBMISSIONS = 4

    def __init__(self, store: ExperimentStore | None = None):
        self._lock = RLock()
        self._sessions: dict[str, dict] = {}
        self.store = store or ExperimentStore()

    def create(self, capture: dict, level: int, unverified_report: str | None = None) -> dict:
        if not capture["snapshot"]["simulation_ready"]:
            raise DiagnosisError("state_error", "A router topology is required.")
        with self._lock:
            session_id = uuid4().hex
            observation = build_initial(capture, level, unverified_report)
            rule = diagnose(observation, session_id)
            truth = derive_truth(capture)
            session = {
                "session_id": session_id, "simulation_run_id": capture["run_id"],
                "step": capture["snapshot"]["step"], "time": capture["snapshot"]["time"],
                "level": level, "prompt_version": PROMPT_VERSION,
                "observation": observation, "prompt": build_prompt(session_id, observation),
                "rule_result": rule.model_dump(), "capture": deepcopy(capture),
                "ground_truth": truth, "additional": [], "rounds": 0, "submissions": 0,
            }
            self._sessions[session_id] = session
            assessment = evaluate(rule, truth, observation, observation["evidence"], 0, None, None)
            self.store.save(self._record(session, "A", "rule", "rule-v1", None,
                                         rule.model_dump(), assessment, None))
            return self._public(session)

    def _session(self, session_id: str) -> dict:
        if session_id not in self._sessions:
            raise KeyError(session_id)
        return self._sessions[session_id]

    @staticmethod
    def _public(session: dict) -> dict:
        return deepcopy({key: session[key] for key in
                         ("session_id", "simulation_run_id", "step", "time", "level",
                          "prompt_version", "observation", "prompt", "rule_result", "rounds")}) | {
            "additional_observation_count": len(session["additional"])
        }

    def get(self, session_id: str) -> dict:
        with self._lock:
            return self._public(self._session(session_id))

    def additional(self, session_id: str, batch: AdditionalRequestBatch) -> dict:
        with self._lock:
            session = self._session(session_id)
            if session["rounds"] >= self.MAX_ROUNDS or len(session["additional"]) + len(batch.requests) > self.MAX_REQUESTS:
                raise DiagnosisError("query_limit", "Additional-observation budget exceeded.")
            try:
                rows = build_additional(session["capture"], batch.requests, len(session["additional"]) + 1)
            except ValueError as error:
                raise DiagnosisError("invalid_request", str(error)) from error
            session["additional"].extend(rows)
            session["rounds"] += 1
            return {
                "session_id": session_id, "captured_step": session["step"],
                "additional_evidence": deepcopy(rows),
                "followup_prompt": build_followup(session_id, rows),
                "additional_observation_count": len(session["additional"]),
                "remaining_rounds": self.MAX_ROUNDS - session["rounds"],
            }

    @staticmethod
    def _parse(raw: str) -> DiagnosisResponse:
        text = raw.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            if len(lines) >= 3 and lines[-1].strip() == "```":
                text = "\n".join(lines[1:-1])
        try:
            data = json.loads(text)
        except json.JSONDecodeError as error:
            raise DiagnosisError("format_error", f"Invalid JSON: {error.msg}") from error
        try:
            return DiagnosisResponse.model_validate(data)
        except ValidationError as error:
            raise DiagnosisError("format_error", str(error)) from error

    def submit(self, session_id: str, submission: ManualSubmission) -> dict:
        with self._lock:
            session = self._session(session_id)
            if session["submissions"] >= self.MAX_SUBMISSIONS:
                raise DiagnosisError("submission_limit", "Diagnosis submission limit exceeded.")
            if submission.method == "C" and not session["additional"]:
                raise DiagnosisError("method_error", "Method C requires at least one additional observation.")
            if submission.method == "B" and session["additional"]:
                raise DiagnosisError("method_error", "Submit Method B before requesting additional observations.")
            session["submissions"] += 1
            raw = submission.raw_response
            try:
                parsed = self._parse(raw)
                if parsed.case_id != session_id:
                    raise DiagnosisError("case_mismatch", "Response case_id does not match the frozen session.")
                routers = set(session["observation"]["router_ids"])
                links = set(session["observation"]["link_ids"])
                if set(parsed.suspected_router_ids) - routers or set(parsed.suspected_link_ids) - links:
                    raise DiagnosisError("hallucination", "Response cites an unknown router or link ID.")
                evidence = session["observation"]["evidence"] + session["additional"]
                if set(parsed.evidence_references) - {row["id"] for row in evidence}:
                    raise DiagnosisError("evidence_error", "Response cites an unknown evidence ID.")
                if len(parsed.requested_observations) > 5:
                    raise DiagnosisError("invalid_request", "Too many requested observations.")
                try:
                    build_additional(session["capture"], parsed.requested_observations, 1)
                except ValueError as error:
                    raise DiagnosisError("invalid_request", str(error)) from error
                assessment = evaluate(
                    parsed, session["ground_truth"], session["observation"], evidence,
                    len(session["additional"]), submission.response_time_seconds,
                    submission.total_time_seconds,
                )
                provider_mode = PROVIDER_MODES[submission.source]
                record = self._record(session, submission.method, provider_mode,
                                      submission.model_name, raw, parsed.model_dump(), assessment, None)
                self.store.save(record)
                rule_record = self.store.list(session_id)[0]
                return deepcopy({
                    "experiment": record, "rule_evaluation": rule_record["evaluation"],
                    "ground_truth": session["ground_truth"],
                })
            except DiagnosisError as error:
                provider_mode = PROVIDER_MODES[submission.source]
                self.store.save(self._record(session, submission.method, provider_mode,
                                             submission.model_name, raw, None, None, error.category))
                raise

    @staticmethod
    def _record(session: dict, method: str, provider_mode: str, model: str,
                raw: str | None, parsed: dict | None, assessment: dict | None,
                error_status: str | None) -> dict:
        return {
            "experiment_id": uuid4().hex, "session_id": session["session_id"],
            "case_id": session["session_id"], "simulation_run_id": session["simulation_run_id"],
            "created_at": datetime.now(timezone.utc).isoformat(), "method": method,
            "model": model, "provider_mode": provider_mode,
            "prompt_version": session["prompt_version"], "observation_level": session["level"],
            "observation_data": deepcopy(session["observation"]),
            "raw_response": raw, "parsed_response": deepcopy(parsed),
            "ground_truth": deepcopy(session["ground_truth"]),
            "evaluation": deepcopy(assessment),
            "additional_observation_count": len(session["additional"]),
            "error_status": error_status,
        }

    def export(self, session_id: str) -> list[dict]:
        with self._lock:
            self._session(session_id)
            rows = self.store.list(session_id)
            if not any(row["method"] in {"B", "C"} for row in rows):
                raise DiagnosisError("not_ready", "Submit a manual response before exporting evaluation data.")
            return rows

    def export_completed(self) -> list[dict]:
        """Exclude sessions without a submitted manual trial from bulk research data."""
        rows = self.store.list()
        completed = {row["session_id"] for row in rows if row["method"] in {"B", "C"}}
        return [row for row in rows if row["session_id"] in completed]

    def summary(self, session_id: str | None = None) -> dict:
        rows = self.export(session_id) if session_id else self.export_completed()
        return summarize(rows)
