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

## Optional knowledge/RAG layer

The repository now includes a dependency-free local knowledge store and BM25 retriever:

```bash
PYTHONPATH=src python scripts/aaip3_rag_manager.py init
PYTHONPATH=src python scripts/aaip3_rag_manager.py ingest --text "CPU inference works with GGUF" --category technical
PYTHONPATH=src python scripts/aaip3_rag_manager.py categorize --all
PYTHONPATH=src python scripts/aaip3_rag_manager.py approve --all
PYTHONPATH=src python scripts/aaip3_rag_manager.py retrieve --query "CPU inference"
```

New knowledge is written as `proposed` by default. A human must run `approve` before it is eligible for Hugging Face publication. `knowledge_search` is available to the agent, while `knowledge_propose` only creates a proposal and cannot silently publish it.

For a private Hugging Face Dataset repository, create a Hugging Face account and a fine-grained write token scoped to that one dataset repository. Put the token in the `HF_TOKEN` GitHub Actions secret or environment variable; never commit it. Then run:

```bash
HF_TOKEN=... PYTHONPATH=src python scripts/aaip3_rag_manager.py sync --hf-repo your-name/aaip3-knowledge
```

The local JSONL/BM25 path works without a Hugging Face account. HF sync is optional and uploads only approved chunks. Embeddings/FAISS can be added later; the first index is intentionally CPU-friendly and auditable.

## Live web search backend

The `web_search` tool can use a real backend instead of the deterministic mock:

- `TAVILY_API_KEY`: Tavily hosted Search API, selected first when configured.
- `SEARXNG_URL`: self-hosted SearXNG instance with JSON enabled.

```bash
TAVILY_API_KEY=... PYTHONPATH=src python scripts/aaip3_live_search_smoke.py --query "Qwen3-4B GGUF"
```

The adapters accept only HTTPS source URLs and preserve titles, URLs, and snippets for citations. The model still does not browse by itself; it calls this configured provider through `ToolRouter`.

If Tavily is not configured or its request fails, the adapter discovers candidate public SearXNG URLs from `https://searx.space/data/instances.json`, filters for HTTPS/normal networking, TLS grade `A-` or better, and monthly uptime at least 80%, then probes at most three candidates sequentially for JSON. Public instances may disable JSON or block automation, so a self-hosted SearXNG instance remains the stable fallback.

### Getting `SEARXNG_URL`

`SEARXNG_URL` is not an API key; it is the base URL of a running SearXNG instance. If you do not operate one, use Tavily and leave `SEARXNG_URL` empty. For a local instance:

```bash
docker compose -f docker-compose.searxng.yml up -d
export SEARXNG_URL=http://127.0.0.1:8080
```

The repository includes `deploy/searxng/settings.yml` with JSON enabled. For GitHub Actions, either use `TAVILY_API_KEY` or deploy SearXNG and set the repository variable `SEARXNG_URL`; do not use a public instance unless its JSON API is explicitly enabled and its terms permit automated access.

## Independent quality evaluation

The frozen cases in `evals/quality_cases.jsonl` are authored for evaluation only and are not training data. The deterministic harness scores answer coverage, retrieval recall, citation coverage, and forbidden-claim safety without an LLM judge:

```bash
PYTHONPATH=src python scripts/aaip3_quality_eval.py validate
PYTHONPATH=src python scripts/aaip3_quality_eval.py evaluate --results /tmp/aaip3-quality-results.jsonl
```

To publish the frozen set to a public or private Hugging Face Dataset under the `AliErfun` account, creation/upload still requires an authenticated write token, but readers of a public dataset do not:

```bash
HF_TOKEN=... PYTHONPATH=src python scripts/aaip3_quality_eval.py publish --public --hf-repo AliErfun/aaip3-quality-eval
PYTHONPATH=src python scripts/aaip3_quality_eval.py pull --hf-repo AliErfun/aaip3-quality-eval
```

You can create the public repository in the Hugging Face web UI first; the `pull` command then works with no token. For a private dataset, omit `--public` and use a scoped `HF_TOKEN`.

## Research and limits

The research trail, counterexamples, rejected assumptions, and checkpoints are recorded in [`docs/ACTIVITY-AND-CHECKPOINT-fa.md`](docs/ACTIVITY-AND-CHECKPOINT-fa.md). A successful build means that the artifact was created and validated; it does not certify model quality, safety, or production readiness.
