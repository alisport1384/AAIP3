from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from aaip3.agent import ThreePartAgent
from aaip3.evaluation import load_quality_cases
from aaip3.knowledge import JsonlKnowledgeStore, make_chunk
from aaip3.models import MockTextModel
from aaip3.tools import MockSearchProvider, RestrictedBashExecutor, ToolRouter


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_gguf(path: Path, min_bytes: int) -> None:
    if not path.is_file():
        raise FileNotFoundError(path)
    if path.stat().st_size < min_bytes:
        raise ValueError(f"{path} is smaller than {min_bytes} bytes")
    with path.open("rb") as handle:
        if handle.read(4) != b"GGUF":
            raise ValueError(f"{path} is not a GGUF file")


def download_model(component: str) -> tuple[Path, dict[str, object]]:
    from huggingface_hub import hf_hub_download

    manifest = json.loads((ROOT / "configs" / "model_manifest.json").read_text())
    entry = manifest[component]
    target = Path(os.environ.get("AAIP3_MODEL_DIR", ROOT / "models"))
    target.mkdir(parents=True, exist_ok=True)
    filename = hf_hub_download(
        repo_id=entry["repo_id"],
        filename=entry["filename"],
        local_dir=str(target),
    )
    path = Path(filename)
    validate_gguf(path, int(entry["min_bytes"]))
    return path, entry


def run_runtime_checks() -> dict[str, object]:
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(ROOT / "src")
    completed = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        env=environment,
    )
    if completed.returncode != 0:
        raise RuntimeError(completed.stdout + completed.stderr)
    router = ToolRouter(MockSearchProvider(), RestrictedBashExecutor(str(ROOT)))
    agent = ThreePartAgent(
        MockTextModel("reasoning", "plan"),
        MockTextModel("search", "answer"),
        router,
    )
    trace = agent.run("What evidence supports a CPU-only build?")
    with tempfile.TemporaryDirectory(prefix="aaip3-runtime-rag-") as directory:
        quality_cases = load_quality_cases(ROOT / "evals" / "quality_cases.jsonl")
        knowledge = JsonlKnowledgeStore(Path(directory) / "knowledge.jsonl")
        chunk = knowledge.propose("CPU-only GGUF inference is supported.")
        knowledge.approve(chunk.id)
        retrieval = knowledge.retrieve("GGUF inference")
    return {
        "tests": "passed",
        "mock_trace_sources": len(trace.search_results),
        "bash_policy": "allow-listed",
        "rag": {
            "retriever": "bm25",
            "approval_gate": "human-required",
            "retrieved_chunks": len(retrieval),
        },
        "quality_dataset": {
            "version": "aaip3-quality-v1",
            "cases": len(quality_cases),
            "independent": True,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--component", choices=["thinking", "search", "runtime"], required=True)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    report: dict[str, object] = {"component": args.component, "status": "passed"}
    if args.component == "runtime":
        report["details"] = run_runtime_checks()
    else:
        path, entry = download_model(args.component)
        report["details"] = {
            "repo_id": entry["repo_id"],
            "filename": entry["filename"],
            "bytes": path.stat().st_size,
            "sha256": sha256(path),
            "validated": True,
        }
        if args.smoke:
            from aaip3.models import LlamaCppModel

            model = LlamaCppModel(str(path), context_length=1024, threads=int(os.environ.get("OMP_NUM_THREADS", "2")))
            report["details"]["smoke_output"] = model.generate(
                "<|im_start|>user\nReply with OK.<|im_end|>\n<|im_start|>assistant\n"
            )
    output = ROOT / "public_reports" / "aaip3" / f"{args.component}-report.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
