"""Collect real Kimi diagnoses (Method B/C) automatically via the Kimi Code membership.

Usage (from the repository root, after putting KIMI_CODE_API_KEY in .env):

    python -m scripts.run_kimi_agent_evaluation --check
    python -m scripts.run_kimi_agent_evaluation
    python -m scripts.run_kimi_agent_evaluation --case single_link --case partition

Results are written to data/experiments/kimi_agent_runs/<UTC timestamp>/.
The API key is never printed or written to the results.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from backend.diagnosis.agent_eval import AgentError, KimiCodeAgentClient, run_evaluation
from backend.diagnosis.scenarios import DEVELOPMENT_CASES


ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--case", action="append", choices=sorted(DEVELOPMENT_CASES),
                        help="Run only these cases (repeatable). Default: all development cases.")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/experiments/kimi_agent_runs")
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    parser.add_argument("--model", help="Override KIMI_CODE_MODEL.")
    parser.add_argument("--delay", type=float, default=5.0, help="Seconds between cases (rate limits).")
    parser.add_argument("--timeout", type=float, default=300.0, help="Seconds per agent call.")
    parser.add_argument("--check", action="store_true",
                        help="Send one tiny prompt to confirm the key, endpoint and model work.")
    args = parser.parse_args(argv)

    try:
        client = KimiCodeAgentClient.from_env(args.env_file, model=args.model, timeout_seconds=args.timeout)
    except AgentError as error:
        print(f"Configuration error: {error}", file=sys.stderr)
        return 2
    print(f"endpoint={client.base_url} model={client.model}")

    if args.check:
        try:
            reply = client('Reply with exactly this JSON and nothing else: {"ok": true}')
        except AgentError as error:
            print(f"Check failed: {error}", file=sys.stderr)
            return 1
        print(f"Check reply ({reply.seconds:.1f}s): {reply.text[:200]}")
        return 0

    result = run_evaluation(client, args.output_dir, args.case, args.delay, client.model)
    for case in result["cases"]:
        print(case["case"], json.dumps(case["steps"], ensure_ascii=False))
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
    print(f"Saved to {result['run_dir']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
