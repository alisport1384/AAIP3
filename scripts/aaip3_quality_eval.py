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


def publish_dataset(dataset: str | Path, repo_id: str, token: str | None, *, private: bool = True) -> dict[str, object]:
    try:
        from huggingface_hub import HfApi
    except ImportError as error:
        raise RuntimeError("huggingface_hub is required for dataset publication") from error
    source = Path(dataset)
    cases = load_quality_cases(source)
    api = HfApi(token=token)
    api.create_repo(repo_id=repo_id, repo_type="dataset", private=private, exist_ok=True)
    api.upload_file(
        path_or_fileobj=str(source),
        path_in_repo="quality_cases.jsonl",
        repo_id=repo_id,
        repo_type="dataset",
        commit_message="Update independent AAIP3 quality cases",
    )
    return {"repo_id": repo_id, "cases": len(cases), "private": private, "token_present": bool(token)}


def pull_public_dataset(
    repo_id: str,
    destination: str | Path,
    filename: str = "quality_cases.jsonl",
) -> dict[str, object]:
    try:
        from huggingface_hub import hf_hub_download
    except ImportError as error:
        raise RuntimeError("huggingface_hub is required for public dataset pull") from error
    target = hf_hub_download(
        repo_id=repo_id,
        filename=filename,
        repo_type="dataset",
        token=False,
        local_dir=str(destination),
    )
    cases = load_quality_cases(target)
    return {
        "repo_id": repo_id,
        "file": str(target),
        "cases": len(cases),
        "token_used": False,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Independent deterministic AAIP3 quality evaluation")
    parser.add_argument("--dataset", default=str(ROOT / "evals" / "quality_cases.jsonl"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("validate", help="Validate the independent quality cases")
    evaluate = commands.add_parser("evaluate", help="Score a JSONL file of model outputs")
    evaluate.add_argument("--results", required=True)
    publish = commands.add_parser("publish", help="Publish the frozen cases to an HF Dataset")
    publish.add_argument("--hf-repo", required=True)
    publish.add_argument("--hf-token-env", default="HF_TOKEN")
    publish.add_argument("--public", action="store_true", help="Create a public dataset; write still requires authentication")
    pull = commands.add_parser("pull", help="Read a public HF Dataset without a token")
    pull.add_argument("--hf-repo", required=True)
    pull.add_argument("--filename", default="quality_cases.jsonl")
    pull.add_argument("--dest", default=str(ROOT / "evals" / "from-hf"))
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
        print_json(publish_dataset(args.dataset, args.hf_repo, token, private=not args.public))
        return
    if args.command == "pull":
        print_json(pull_public_dataset(args.hf_repo, args.dest, args.filename))
        return


if __name__ == "__main__":
    main()
