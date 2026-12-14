from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from aaip3.search_backends import SearchBackendError, live_search_provider_from_env


def main() -> None:
    parser = argparse.ArgumentParser(description="Smoke-test a configured live web search backend")
    parser.add_argument("--query", default="official Qwen3-4B-Thinking-2507 GGUF")
    parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args()
    try:
        provider = live_search_provider_from_env()
        sources = provider.search(args.query, limit=args.limit)
    except SearchBackendError as error:
        print(json.dumps({"status": "failed", "error": str(error)}, ensure_ascii=False))
        raise SystemExit(1)
    report = {
        "status": "passed" if sources else "empty",
        "backend": getattr(provider, "last_provider", type(provider).__name__),
        "query": args.query,
        "results": [
            {"title": source.title, "url": source.url, "snippet": source.snippet}
            for source in sources
        ],
    }
    output = ROOT / "public_reports" / "aaip3" / "live-search-report.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
