"""Manage local synthetic inputs and screen events with the local model."""
import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from langchain_ollama import ChatOllama

from .fit import make_assessor
from .selection import Event, Store, parse_time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="outputs/screening.sqlite3", help="Local SQLite path")
    commands = parser.add_subparsers(dest="command", required=True)
    seed = commands.add_parser("seed", help="Load the included synthetic demo profile and opportunities")
    seed.add_argument("--fixture", default="data/demo.json")
    for name in ("profile", "opportunity"):
        sub = commands.add_parser(name, help=f"Save one {name} JSON file")
        sub.add_argument("file")
    show = commands.add_parser("show", help="Show a stored profile or opportunity")
    show.add_argument("kind", choices=["profile", "opportunity"])
    show.add_argument("id")
    process = commands.add_parser("process", help="Screen one event JSON file")
    process.add_argument("--profile", required=True)
    process.add_argument("--event", required=True)
    process.add_argument("--as-of", help="Timezone-aware replay time; defaults to current UTC")
    args = parser.parse_args()
    path = Path(args.db)
    path.parent.mkdir(parents=True, exist_ok=True)
    store = Store(path)
    try:
        if args.command == "seed":
            data = json.loads(Path(args.fixture).read_text(encoding="utf-8"))
            store.seed(data["profile"], data["opportunities"])
            print("Loaded profile and", len(data["opportunities"]), "opportunities.")
        elif args.command in {"profile", "opportunity"}:
            data = json.loads(Path(args.file).read_text(encoding="utf-8"))
            value = store.save_profile(data) if args.command == "profile" else store.save_opportunity(data)
            print("Saved", args.command, value.id)
        elif args.command == "show":
            value = store.get_profile(args.id) if args.kind == "profile" else store.get_opportunity(args.id)
            print(value.model_dump_json(indent=2))
        else:
            data = json.loads(Path(args.event).read_text(encoding="utf-8"))
            Event.model_validate(data)
            load_dotenv()
            name = os.getenv("OLLAMA_MODEL", "qwen3-coder:30b")
            model = ChatOllama(model=name, num_ctx=8192, num_predict=300,
                               **({"think": False} if name.startswith("qwen3.5") else {}))
            now = parse_time(args.as_of) if args.as_of else datetime.now(timezone.utc)
            result = store.process(args.profile, data, now, make_assessor(model))
            if result["action"] != "IGNORE":
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                print("IGNORE:", result["reason"])
    finally:
        store.close()


if __name__ == "__main__":
    main()
