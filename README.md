# OpportunityOS

An event-driven personal agent that discovers opportunities and proposes feasible preparation plans, then replans when conditions change.

**Status:** Initial development scaffold. The agent connection smoke test is provided; production planning, persistence, approval and evaluation are not implemented yet.

## Setup (macOS / Linux)

Python 3.11 or 3.12 recommended.

```sh
git clone https://github.com/swimmerRAt/OpportunityOS.git
cd OpportunityOS
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Set OPENAI_API_KEY in your local .env file and change OPENAI_MODEL if necessary. Never commit .env. An API account and billing are separate from a ChatGPT subscription. Set a project budget/usage alerts at the provider; alerts are not guaranteed hard spending limits.

```sh
python -m opportunity_os.smoke --offline
python -m pytest -q
python -m opportunity_os.smoke --live
```

Offline checks do not call an LLM. Live checks call the provider and may incur charges; they read only synthetic fixture data and require the model to actually invoke the read-only tool. The model is configurable. Dependency pins are initial candidate versions, not a fully resolved lockfile; run pip freeze after successful installation. The live path is not yet verified.

## Structure

- opportunity_os/: smoke test, fixture loading; add agent/planner/validator/persistence modules here.
- data/: public contest snapshot and synthetic user/opportunity/event examples.
- tests/: offline validation tests.
- docs/: development milestones.
- outputs/: runtime output (ignored by Git).

## Scope

Local event replay, personalized decisions, constraint-aware planning, plan revisions, approval and audit logs are the intended MVP. No real applications, calendar writes, crawling or background server in the hackathon scope. Synthetic events must never be represented as real changes to official announcements.

Reference: https://docs.langchain.com/oss/python/deepagents/quickstart
