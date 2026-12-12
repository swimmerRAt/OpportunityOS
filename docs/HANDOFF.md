# OpportunityOS — development handoff
Snapshot: 2026-12-12 KST.

## Product
OpportunityOS is a proactive personal opportunity and preparation-plan agent for busy students. The distinguishing feature is constraint-aware replanning, not simply recommending competitions. Use local event replay with public opportunity snapshots and synthetic profiles/events. The user approved the topic; the name is provisional.

## Hackathon requirements
Official announcement: https://aifactory.space/ko/competitions/9326
Submission deadline: 2026-12-21 20:00 KST; internal target 18:00.
User confirmed the public submission requirements and no separate prescribed template: 10-page description (work/team name, problem, before/after), <=3 minute demo (user/problem, normal flow, duplicate/correction/rejection example, result), fixed repository commit or ZIP, README, sample data, execution instructions, >=5 actual core execution records, Deep Agents steps, existing vs new assets, known limitations. Confirm upload format and registration separately.

## Implementation contract
Inputs: profile (goals, skills, eligibility, timezone, availability and protected slots), opportunity (id/version, source, observed time, deadline, requirements, eligibility), event (id/type/entity/version/payload), existing tasks and plans. Decisions: IGNORE, DEFER, REQUEST_INFO, PROPOSE_NEW, PROPOSE_REPLAN. Approval is a separate state transition.
Flow: event normalization/deduplication -> context tools -> Deep Agents semantic decision and task decomposition -> deterministic validation and schedule placement -> proposal/diff or silence -> explicit approval and version revalidation -> atomic SQLite commit and Markdown export -> JSONL trace.
Hard constraints: deadline, availability, fixed commitments, dependencies, completed tasks, explicit eligibility and approval. Missing conditions are not treated as fulfilled. If mandatory work cannot fit, defer or request information, not a fabricated feasible plan. Keep confirmed state on rejection and suppress repeated unchanged proposals.
Stack: Python 3.11/3.12, Deep Agents, LangGraph checkpointing/interrupt, Pydantic, SQLite, pytest, JSONL, CLI; Streamlit optional. Check actual SDK version and API signature before implementation. Avoid exposing default filesystem/shell tools. Local app with external model API is not fully offline.

## Verified baseline
Repository scaffold committed in f5611f1953dc34bcf0ede577b39a677200524712; fixture reference time fixed in 155a1ec883f9cc9432e8c9dbe5b2f654db6b7a28.
Files: README.md, requirements.txt, .env.example, .gitignore, data/demo.json, opportunity_os/fixtures.py, opportunity_os/smoke.py, tests/test_fixtures.py, docs/MVP.md.
Remote commit/file creation verified. Dependency installation, offline tests, live tool calling and approval resume have NOT been verified in the development environment. Initial dependency pins and model name are candidates, not validated. No actual planning, persistence, UI or evaluation implementation yet. Registration/team status unverified.

## Immediate task (Dec 13 work started early)
1. Inspect current repository and local Python; create .venv and verify dependency versions from official sources, correcting pins if needed.
2. Install requirements, run python -m opportunity_os.smoke --offline and python -m pytest -q; record actual output.
3. Configure the local .env with a user-provided API key (never request it in chat or commit it), set API budget/usage alerts; run python -m opportunity_os.smoke --live only after authorization. Validate that the required tool was actually called.
4. Dec 14 PoC: prove human approval interrupt and resume using an actual checkpoint and read-only or sandboxed dummy action; test rejection and stale versions. Freeze evaluation labels before tuning.
5. Report changed files, test results and remaining blockers; update this handoff.

## Remaining milestones
- Dec 15: profile/opportunity/event schemas, SQLite, eligibility/deadline/dedup checks and decisions.
- Dec 16: task decomposition, mandatory/optional, deterministic schedule and constraint tests.
- Dec 17: deadline/calendar changes, replanning and before/after diff.
- Dec 18: approval/rejection, persistence, trace, Markdown output, E2E tests, feature freeze.
- Dec 19: fixed evaluation fixtures, baseline comparisons and actual logs; minimal UI only if time permits.
- Dec 20: 10-page description, <=3 minute video, README and examples.
- Dec 21: clean install/reproduction, secret scan, fixed commit/ZIP, upload by 18:00 internal target.

## Evaluation
Target 40 events (10 development / 30 held-out evaluation), split stateful sequences as groups. Predefine action and state expectations. Compare rule filter and same-model single prompt against full system, reporting comparable metrics and unavailable functions separately. Intervention precision/recall/F1, exact action accuracy, duplicate suppression, schedule/eligibility/approval violations, task completion, personalization pairs, latency/cost. Targets 90% precision/recall, zero hard constraint or unauthorized state changes; these are not results. Record >=5 real traces including action, silence, defer and rejection. Never fabricate evaluation. Reproduce fixed event replay and report limitations.

## Demo
New eligible opportunity -> valid draft and approval -> commit -> repeated event ignored -> deadline/calendar changed -> proposed replan -> rejection leaves confirmed plan unchanged (warn if infeasible). Show different decisions for different synthetic profiles. Preserve provenance and state changes; use no real personal accounts.
