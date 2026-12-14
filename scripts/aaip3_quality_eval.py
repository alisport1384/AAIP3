from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from aaip3.evaluation import EvaluationOutput, evaluate_outputs, load_quality_cases


def print_json(value: object) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def load_outputs(path: str | Path) -> list[EvaluationOutput]:
    source = Path(path)
    outputs: list[EvaluationOutput] = []
    seen: set[str] = set()
    with source.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                output = EvaluationOutput.from_dict(json.loads(line))
            except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
                raise ValueError(f"invalid evaluation output on line {line_number}: {error}") from error
            if output.case_id in seen:
                raise ValueError(f"duplicate evaluation output id: {output.case_id}")
            seen.add(output.case_id)
            outputs.append(output)
    return outputs


def publish_dataset(dataset: str | Path, repo_id: str, token: str | None) -> dict[str, object]:
    try:
        from huggingface_hub import HfApi
    except ImportError as error:
        raise RuntimeError("huggingface_hub is required for dataset publication") from error
    source = Path(dataset)
    cases = load_quality_cases(source)
    api = HfApi(token=token)
    api.create_repo(repo_id=repo_id, repo_type="dataset", private=True, exist_ok=True)
    api.upload_file(
        path_or_fileobj=str(source),
        path_in_repo="quality_cases.jsonl",
        repo_id=repo_id,
        repo_type="dataset",
        commit_message="Update independent AAIP3 quality cases",
    )
    return {"repo_id": repo_id, "cases": len(cases), "private": True, "token_present": bool(token)}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Independent deterministic AAIP3 quality evaluation")
    parser.add_argument("--dataset", default=str(ROOT / "evals" / "quality_cases.jsonl"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("validate", help="Validate the independent quality cases")
    evaluate = commands.add_parser("evaluate", help="Score a JSONL file of model outputs")
    evaluate.add_argument("--results", required=True)
    publish = commands.add_parser("publish", help="Publish the frozen cases to a private HF Dataset")
    publish.add_argument("--hf-repo", required=True)
    publish.add_argument("--hf-token-env", default="HF_TOKEN")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    cases = load_quality_cases(args.dataset)
    if args.command == "validate":
        print_json({"dataset": args.dataset, "version": "aaip3-quality-v1", "cases": len(cases), "valid": True})
        return
    if args.command == "evaluate":
        outputs = load_outputs(args.results)
        report = evaluate_outputs(cases, outputs)
        print_json(report.to_dict())
        return
    if args.command == "publish":
        token = os.environ.get(args.hf_token_env)
        print_json(publish_dataset(args.dataset, args.hf_repo, token))
        return


if __name__ == "__main__":
    main()
