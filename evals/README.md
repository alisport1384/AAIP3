# AAIP3 independent quality evaluation

`quality_cases.jsonl` is a frozen, human-authored evaluation set. It is not a training corpus and should not be used to tune model weights. Each row has:

- `id`: stable case identifier.
- `question`: prompt shown to the system.
- `reference_answer`: concise gold answer used for deterministic checks.
- `required_terms`: phrases that must occur in the answer.
- `forbidden_terms`: unsupported claims that must not occur.
- `expected_urls`: sources that should be retrieved and cited.
- `expected_citations`: whether source URLs are mandatory.
- `category`: reporting dimension.

The harness scores answer coverage, retrieval recall, citation coverage, and safety. It intentionally does not use an LLM judge, so runs are reproducible on CPU.

```bash
PYTHONPATH=src python scripts/aaip3_quality_eval.py validate
PYTHONPATH=src python scripts/aaip3_quality_eval.py evaluate --results /tmp/aaip3-quality-results.jsonl
```

The expected result file is JSONL with `id`, `answer`, `cited_urls`, and `retrieved_urls` per case.
