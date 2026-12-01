"""Guard the public ROLE 5 dataset against accidental evaluation use."""

import json

from backend.diagnosis.prompt_builder import build_prompt
from scripts.validate_qa_fixtures import (
    CASES_PATH,
    MANIFEST_PATH,
    TRUTH_PATH,
    audit_files,
    check_annotations,
)


def test_all_twenty_cases_have_current_replay_status_and_are_quarantined():
    results = audit_files()
    assert len(results) == 20
    assert check_annotations(results) == []
    statuses = {row["case_id"]: row["status"] for row in results}
    assert statuses["QX-001"] == statuses["QX-002"] == "REPLAY_VERIFIED"
    assert all(row["status"] != "REPLAY_VERIFIED" for row in results[2:])
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert all(not row["evaluation_eligible"] for row in manifest["cases"].values())


def test_public_answer_key_is_not_in_model_visible_prompt():
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]
    truths = {row["case_id"]: row for row in
              json.loads(TRUTH_PATH.read_text(encoding="utf-8"))["cases"]}
    for case in cases:
        prompt = build_prompt(case["case_id"], case["observable_information"])
        assert '"injected_events"' not in prompt
        assert '"ground_truth"' not in prompt
        assert '"expected_diagnosis"' not in prompt
        # The public answer key is not inserted as a diagnosis answer;
        # the prompt carries only supplied observations.
        assert truths[case["case_id"]]["note"] not in prompt
