"""Create, review and explicitly approve local synthetic plans."""
import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from langchain_ollama import ChatOllama

from .decompose import decompose
from .plan_store import PlanStore, render_markdown
from .selection import parse_time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="outputs/screening.sqlite3")
    sub = parser.add_subparsers(dest="command", required=True)
    propose = sub.add_parser("propose")
    propose.add_argument("--profile", required=True)
    propose.add_argument("--opportunity", required=True)
    propose.add_argument("--event", required=True)
    propose.add_argument("--as-of", help="Synthetic replay time with timezone")
    mode = propose.add_mutually_exclusive_group(required=True)
    mode.add_argument("--tasks", help="JSON task file")
    mode.add_argument("--local", action="store_true", help="Decompose tasks with local Ollama")
    show = sub.add_parser("show")
    show.add_argument("proposal_id")
    for cmd in ("approve", "reject"):
        part = sub.add_parser(cmd)
        part.add_argument("proposal_id")
        part.add_argument("--as-of", help="Synthetic replay time with timezone")
    export = sub.add_parser("markdown")
    export.add_argument("--profile", required=True)
    export.add_argument("--opportunity", required=True)
    export.add_argument("--output", required=True)
    audit = sub.add_parser("audit")
    audit.add_argument("--output", required=True)
    args = parser.parse_args()
    path = Path(args.db)
    path.parent.mkdir(parents=True, exist_ok=True)
    store = PlanStore(path)
    try:
        now = parse_time(args.as_of) if getattr(args, "as_of", None) else datetime.now(timezone.utc)
        if args.command == "propose":
            if args.tasks:
                tasks = json.loads(Path(args.tasks).read_text(encoding="utf-8"))
            else:
                load_dotenv()
                name = os.getenv("OLLAMA_MODEL", "qwen3-coder:30b")
                model = ChatOllama(model=name, num_ctx=8192, num_predict=900,
                                   **({"think": False} if name.startswith("qwen3.5") else {}))
                tasks = decompose(model, store.get_profile(args.profile), store.get_opportunity(args.opportunity))
            result = store.propose(args.profile, args.opportunity, args.event, tasks, now,
                                   task_source="local_deep_agent" if args.local else "provided")
            print(json.dumps(result, ensure_ascii=False, indent=2))
        elif args.command == "show":
            print(json.dumps(store.get_proposal(args.proposal_id), ensure_ascii=False, indent=2))
        elif args.command in {"approve", "reject"}:
            print(json.dumps(store.decide(args.proposal_id, args.command == "approve", now), ensure_ascii=False, indent=2))
        elif args.command == "markdown":
            plan = store.get_plan(args.profile, args.opportunity)
            if plan is None:
                raise ValueError("No confirmed plan")
            Path(args.output).write_text(render_markdown(plan), encoding="utf-8")
            print("Wrote", args.output)
        else:
            store.export_audit(args.output)
            print("Wrote", args.output)
    finally:
        store.close()


if __name__ == "__main__":
    main()
