from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from aaip3.knowledge import (
    CATEGORIES,
    HuggingFaceKnowledgeStore,
    JsonlKnowledgeStore,
    make_chunk,
)


def print_json(value: object) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def read_text(args: argparse.Namespace) -> str:
    if args.text is not None:
        return args.text
    return Path(args.file).read_text(encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="CPU-friendly AAIP3 knowledge/RAG manager")
    parser.add_argument("--store", default=str(ROOT / "data" / "knowledge.jsonl"))
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("init", help="Create an empty local JSONL knowledge store")

    ingest = commands.add_parser("ingest", help="Add a proposed knowledge chunk")
    text_group = ingest.add_mutually_exclusive_group(required=True)
    text_group.add_argument("--text")
    text_group.add_argument("--file")
    ingest.add_argument("--category", choices=CATEGORIES)
    ingest.add_argument("--source-url")
    ingest.add_argument("--tag", action="append", default=[])
    ingest.add_argument(
        "--status",
        choices=["proposed", "approved"],
        default="proposed",
        help="Use approved only for trusted input; model output should remain proposed",
    )

    categorize = commands.add_parser("categorize", help="Classify a chunk or all chunks")
    categorize.add_argument("--id")
    categorize.add_argument("--all", action="store_true")

    approve = commands.add_parser("approve", help="Mark a proposed chunk as approved for publication")
    approve.add_argument("--id")
    approve.add_argument("--all", action="store_true")

    retrieve = commands.add_parser("retrieve", help="Retrieve relevant chunks")
    retrieve.add_argument("--query", required=True)
    retrieve.add_argument("--limit", type=int, default=5)
    retrieve.add_argument("--include-proposed", action="store_true")

    sync = commands.add_parser("sync", help="Publish approved chunks to a private HF Dataset")
    sync.add_argument("--hf-repo", required=True)
    sync.add_argument("--hf-token-env", default="HF_TOKEN")
    sync.add_argument("--pull", action="store_true", help="Pull existing chunks before publishing")
    sync.add_argument("--commit-message", default="Update approved knowledge")

    commands.add_parser("status", help="Show local knowledge counts")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    store = JsonlKnowledgeStore(args.store)

    if args.command == "init":
        store.ensure_exists()
        print_json({"store": str(store.path), "created": True})
        return

    if args.command == "ingest":
        chunk = make_chunk(
            read_text(args),
            category=args.category,
            source_url=args.source_url,
            tags=args.tag,
            status=args.status,
        )
        print_json(store.upsert(chunk).to_dict())
        return

    if args.command == "categorize":
        chunks = store.load()
        selected = chunks if args.all else [chunk for chunk in chunks if chunk.id == args.id]
        if not args.all and not selected:
            raise SystemExit(f"chunk not found: {args.id}")
        print_json([store.categorize(chunk.id).to_dict() for chunk in selected])
        return

    if args.command == "approve":
        chunks = store.load()
        selected = chunks if args.all else [chunk for chunk in chunks if chunk.id == args.id]
        if not args.all and not selected:
            raise SystemExit(f"chunk not found: {args.id}")
        print_json([store.approve(chunk.id).to_dict() for chunk in selected])
        return

    if args.command == "retrieve":
        print_json([result.to_dict() for result in store.retrieve(args.query, limit=args.limit, include_proposed=args.include_proposed)])
        return

    if args.command == "status":
        print_json({"store": str(store.path), **store.counts()})
        return

    if args.command == "sync":
        token = os.environ.get(args.hf_token_env)
        remote = HuggingFaceKnowledgeStore(args.hf_repo, token=token)
        if args.pull:
            pulled = remote.pull(store)
        else:
            pulled = 0
        result = remote.sync(store, commit_message=args.commit_message)
        result["pulled_chunks"] = pulled
        result["token_present"] = bool(token)
        print_json(result)
        return


if __name__ == "__main__":
    main()
