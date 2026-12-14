"""Minimal offline and opt-in live Deep Agents smoke checks."""
import argparse
import json
import os
from .fixtures import load_demo

def run_offline():
    data = load_demo()
    print(f"Offline fixture OK: {len(data['opportunities'])} opportunities, "
          f"{len(data['events'])} events")
    return data

def run_live(provider="openai", review=False):
    from dotenv import load_dotenv
    load_dotenv()
    from .agent import create_demo_agent

    calls = []
    if provider == "ollama":
        from langchain_ollama import ChatOllama
        model_name = os.getenv("OLLAMA_MODEL", "qwen3-coder:30b")
        model = ChatOllama(model=model_name, num_ctx=8192, num_predict=600,
                           **({"think": False} if model_name.startswith("qwen3.5") else {}))
    else:
        if not os.getenv("OPENAI_API_KEY"):
            raise SystemExit("Set OPENAI_API_KEY locally in .env before the live test.")
        from langchain_openai import ChatOpenAI
        model = ChatOpenAI(model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
                           timeout=30, max_retries=0, max_tokens=600)
    agent = create_demo_agent(model, provider=provider, calls=calls)
    result = agent.invoke(
        {"messages": [{"role": "user", "content": "Call get_demo_context and suggest brief preparation steps."}]},
        config={"recursion_limit": 8},
    )
    if not calls:
        raise RuntimeError("Smoke test failed: required tool was not called.")
    print("Deep Agents live tool call OK:", calls)
    print(result["messages"][-1].content)
    if review:
        from .approval import run_interactive
        run_interactive(str(result["messages"][-1].content))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--offline", action="store_true")
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--local", action="store_true", help="Run with local Ollama")
    parser.add_argument("--review", action="store_true", help="Review the model draft in memory")
    args = parser.parse_args()
    if args.review and args.offline:
        parser.error("--review requires --local or --live")
    if args.live or args.local:
        run_live("ollama" if args.local else "openai", review=args.review)
    else:
        run_offline()

if __name__ == "__main__":
    main()
