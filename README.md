# AAIP3 — CPU-only three-part agent pipeline

AAIP3 is a small, auditable integration pipeline for three components:

1. `Qwen/Qwen3-4B-Thinking-2507` as the reasoning core.
2. `Intelligent-Internet/II-Search-4B` as the search specialist, served through a live search backend.
3. A software layer for tool routing, citations, guarded Bash, translation hand-off, and activity reporting.

The repository does not claim that a 4B model is trained from scratch on a CPU runner. The 4B checkpoints are downloaded and validated as quantized GGUF files. CPU-only is used for packaging, smoke checks, and lightweight adapter work. Full 4B fine-tuning is intentionally out of scope for the hosted CPU workflow.

## CPU workflow

The workflow `.github/workflows/aaip3_cpu_three_part.yml` runs the contract tests first, then builds three independent components in parallel:

- `thinking`: downloads and validates `Qwen3-4B-Thinking-2507-Q4_K_M.gguf`.
- `search`: downloads and validates `II-Search-4B-q4_k_m.gguf`.
- `runtime`: runs the tool, citation, and guarded-Bash tests.

Each job writes a JSON report under `public_reports/aaip3/` and uploads it as a GitHub Actions artifact. Model files are not committed to Git.

## Local checks

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
PYTHONPATH=src python scripts/aaip3_build_component.py --component runtime
```

To prepare a model locally:

```bash
python -m pip install -r requirements-models.txt
PYTHONPATH=src python scripts/aaip3_build_component.py --component thinking
PYTHONPATH=src python scripts/aaip3_build_component.py --component search
```

The search checkpoint still needs a real search service for live web results. The repository includes a deterministic mock provider for tests and development.

## Research and limits

The research trail, counterexamples, rejected assumptions, and checkpoints are recorded in [`docs/ACTIVITY-AND-CHECKPOINT-fa.md`](docs/ACTIVITY-AND-CHECKPOINT-fa.md). A successful build means that the artifact was created and validated; it does not certify model quality, safety, or production readiness.
