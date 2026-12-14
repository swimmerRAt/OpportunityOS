# OpportunityOS

An event-driven personal agent that discovers opportunities and proposes feasible preparation plans, then replans when conditions change.

**Status:** Local synthetic opportunity screening, task decomposition, deterministic scheduling and explicit version-checked plan approval are available. The end-to-end flow is a limited MVP; see the limitations below before feature freeze.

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

For a local smoke test, install and start Ollama and make sure `qwen3-coder:30b` is available (`ollama list`). The local model requires no API key. Set `OLLAMA_MODEL` in `.env` to use another installed tool-capable model; the default is `qwen3-coder:30b`.

```sh
python -m opportunity_os.smoke --offline
python -m pytest -q
python -m opportunity_os.smoke --local
python -m opportunity_os.smoke --local --review
```

To use OpenAI instead, set `OPENAI_API_KEY` in your local `.env` and adjust `OPENAI_MODEL` if necessary. Never commit `.env`. An API account and billing are separate from a ChatGPT subscription. Set a project budget/usage alerts at the provider; alerts are not guaranteed hard spending limits.

```sh
python -m opportunity_os.smoke --live
```

Use `--review` to review the generated draft: enter `y` to approve the demonstration or anything else to reject it. Neither choice saves a plan. The in-memory checkpoint is lost when the process exits; this is not production approval. `python -m opportunity_os.approval` demonstrates the interrupt without a model.

Offline checks do not call an LLM. The local check uses Ollama with an 8192-token context; thinking is disabled when using Qwen3.5. The OpenAI live check calls the provider and may incur charges. Both model checks use synthetic fixture data and require the model to invoke the context tool. The verified local Python environment is recorded in `requirements-lock.txt` (install with `python -m pip install -r requirements-lock.txt`); a fresh install has not been tested.

## Google 캘린더 읽기 전용 비교

Streamlit의 **내 일정 비교**는 사용자가 지정한 시간에서 선택한 Google 캘린더의 바쁨 시간을 빼고, 공개 공고 스냅샷의 마감 전 후보 시간, 조건부 추천과 준비 초안을 보여 줍니다. 일정 제목은 읽지 않고, 캘린더를 수정하지 않습니다. 목표와 공개 공고는 로컬 Ollama에 전달하지만 바쁨 시간은 모델이나 로그에 전달하지 않습니다. 공고별 초안은 각각 독립적이며 모두 동시에 가능한 계획이라는 뜻은 아닙니다. ChatGPT의 연결과 별개로 로컬 앱에서 OAuth 클라이언트 설정 및 본인 승인이 필요합니다. [초기 설정과 제한 사항](docs/GOOGLE_CALENDAR.md)을 참고하세요. 실제 Google OAuth와 API 호출은 아직 사용자 인증이 없어 검증되지 않았습니다.

## 내 준비 관리 (실사용, 로컬 AI)

`python -m streamlit run streamlit_app.py`를 실행하면 기본 화면이 **내 준비 관리**입니다. Ollama가 실행 중이어야 합니다(`.env`의 `OLLAMA_MODEL`, 기본 `qwen3-coder:30b`).

0. **추천 공고**: 프로필과 캘린더를 반영해 공개 공고 스냅샷(`data/public/opportunities-2026-12-14.json`, 16건, 대부분 2차 출처)과 저장한 공고를 `추천 / 확인 필요 / 제외`로 정리합니다. 마감·학년·참가 대상 제한·마감 전 남은 가능 시간을 규칙으로 먼저 거르고, 통과한 공고만 로컬 AI가 목표 관련성을 판단합니다(결과는 캐시). **내 공고로 담기**로 공고 화면에 옮겨 제출물과 자격을 원문과 비교해 채운 뒤 판단·계획합니다. 실시간 수집은 하지 않습니다.
1. **내 프로필**: 학년, 목표, 요일별 준비 가능 시간(`19:00-22:00` 형식), 제외할 일정을 저장합니다. 사이드바에서 **Google로 로그인**하면 **일정 가져오기**로 Google 캘린더의 바쁜 시간(제목 제외)을 제외 일정에 넣을 수 있습니다. 로그인하려면 최초 1회 OAuth 클라이언트 설정이 필요합니다([설정 방법](docs/GOOGLE_CALENDAR.md)). 로그인 없이 직접 입력해도 됩니다. 요일 패턴은 저장한 날부터 지정한 일수만큼 날짜별 시간으로 펼쳐집니다. 기간이 지나면 다시 저장해 갱신합니다.
2. **공고**: 공고 본문을 붙여 넣고 **AI로 항목 채우기**를 누르면 로컬 모델이 제목, 마감, 제출물 초안을 채웁니다. 원문과 비교해 고친 뒤 저장합니다. 학년 외 지원 자격은 사용자가 직접 확인해 체크해야 하며, 체크하지 않으면 `추가 확인 필요`로 남습니다. 같은 URL을 다시 저장하면 새 공고가 아니라 기존 공고의 새 버전이 됩니다. **판단하기** → **준비계획 초안 만들기** 순서로 진행합니다.
3. **내 계획**: 초안을 승인하거나 거절합니다. 확정 계획의 작업을 **완료**로 표시할 수 있고, 시간이 지난 작업이 있으면 **남은 작업 다시 배치**로 지금 이후의 가능 시간에 다시 넣는 초안을 만듭니다(AI 미사용). 공고를 수정하면 다시 판단해 `계획 다시 검토`가 나오고, 새 초안과 확정 계획을 비교해 승인할 수 있습니다. 거절하면 확정 계획은 그대로입니다.

기준 시각은 실제 현재 시각(서울)입니다. 새 초안은 검토 시간을 두기 위해 15분 이상 뒤의 30분 단위 시각부터 배치합니다. 데이터는 Git에서 제외된 `outputs/private/personal.sqlite3`(`OPPORTUNITY_PERSONAL_DB`로 변경 가능)에만 저장됩니다. 모델에는 목표와 공고 내용만 전달되고 시간표는 전달되지 않습니다. 공고 본문은 신뢰할 수 없는 입력으로 다루지만, 추출 결과에 공고 속 문장이 그대로 옮겨질 수 있으니 저장 전에 확인하세요. 캘린더에는 쓰지 않으며, 일정이 바뀌면 다시 가져와야 합니다(자동 동기화 없음).

## Streamlit demo

To use the synthetic demo, choose **합성 데모** at the top of the sidebar.

From the project directory, with the virtual environment active:

```sh
python -m streamlit run streamlit_app.py
```

Open `http://127.0.0.1:8501` if the browser does not open. Stop the server with `Ctrl+C`. On the left, click **예제 데이터 준비**; then select an opportunity and click **공고 판단하기**. Open **준비계획** to create a draft and explicitly approve or reject it. Approved synthetic plans can be downloaded as Markdown; the **실행 기록** page shows and exports the latest 100 local records.

The default **로컬 AI** mode requires a running Ollama model. **고정 예제** is an offline practice mode: it uses a fixed relevance judgment and predefined tasks, not an AI result. The synthetic planning UI is a replay fixed at 2026-12-14 09:00 KST and uses a separate local database at `outputs/streamlit-demo.sqlite3`; it does not read or write a real calendar or submit applications. It reuses the same screening and approval code and checks as the CLI, but does not share the CLI's default database. Repeated events are suppressed and seeding does not overwrite modified data. To start a separate demonstration, set `OPPORTUNITY_UI_DB` to a new local SQLite path before starting the app.

## Opportunity screening

With Ollama running and the local model installed, initialize synthetic demo data and screen one event:

```sh
python -m opportunity_os.screen seed
python -m opportunity_os.screen show profile demo-student
python -m opportunity_os.screen show opportunity demo-vision
python -m opportunity_os.screen process --profile demo-student --event data/events/new-vision.json --as-of 2026-12-14T09:00:00+09:00
```

The `--as-of` argument fixes the replay clock; omit it for the current time. `seed` is repeatable for identical records; if an existing profile or opportunity has changed, it stops without overwriting or partially importing data. Rerun the same event to see duplicate suppression. SQLite state is stored under the ignored `outputs/screening.sqlite3`; to run a fresh independent demo, specify a new path such as `--db outputs/another-demo.sqlite3` **before** the subcommand for both `seed` and `process`.

You can also try an ineligible synthetic opportunity and an event with unknown eligibility:

```sh
python -m opportunity_os.screen opportunity data/examples/ineligible-opportunity.json
python -m opportunity_os.screen process --profile demo-student --event data/examples/ineligible-event.json --as-of 2026-12-14T09:00:00+09:00
python -m opportunity_os.screen process --profile demo-student --event data/examples/unknown-eligibility-event.json --as-of 2026-12-14T09:00:00+09:00
```

These events are synthetic. The second event refers to the public announcement snapshot, whose eligibility was not verified in the fixture; it does not assert a change to the real announcement.

Use `python -m opportunity_os.screen profile path/to/profile.json` and `python -m opportunity_os.screen opportunity path/to/opportunity.json` to add or update local records, then pass a separate event JSON to `process`. Profile data is limited to explicitly synthetic examples. Reusing an event ID with different contents or changing an opportunity without increasing its version is rejected. Changed snapshots must be saved first with a new version; event payload patches and replan processing are not implemented. An `OPPORTUNITY_UPDATED` event is deferred when it otherwise passes checks.

The screening order is deduplication, deadline and eligibility checks, and a local model judgment of goal relevance. Eligibility requires an explicit `conditions_complete: true`; omitted or unsupported conditions remain unknown. The aggregate available-time check only runs when both available and mandatory minutes are specified. No schedule feasibility is established. The model sees only a read-only synthetic context tool; malformed model output fails without recording a decision, allowing retry. Semantic judgments can still be wrong or influenced by untrusted opportunity text. `PROPOSE_NEW` means a candidate for future planning, not permission to modify a plan. Only exact normalized source URLs (or IDs if no URL is present) are deduplicated; independently worded copies without the same identity may not be detected.

## Synthetic planning and approval

The following commands use a separate demo database. Start Ollama first. All examples are synthetic and `--as-of` fixes a replay clock; never use that flag as a substitute for the current time in a real workflow.

```sh
python -m opportunity_os.screen --db outputs/planning-demo.sqlite3 seed
python -m opportunity_os.screen --db outputs/planning-demo.sqlite3 profile data/examples/planning-profile.json
python -m opportunity_os.screen --db outputs/planning-demo.sqlite3 process --profile demo-student --event data/events/new-vision.json --as-of 2026-12-14T09:00:00+09:00
python -m opportunity_os.plan --db outputs/planning-demo.sqlite3 propose --profile demo-student --opportunity demo-vision --event vision-new-1 --local --as-of 2026-12-14T09:00:00+09:00
```

The final command prints a pending proposal, including a unique `id`, task estimates, schedule, previous plan and changes. Review those details. To approve, copy its ID into the next command in place of `PROPOSAL_ID`. Use `reject` instead of `approve` to reject. These explicit commands affect only the local demo database.

```sh
python -m opportunity_os.plan --db outputs/planning-demo.sqlite3 show PROPOSAL_ID
python -m opportunity_os.plan --db outputs/planning-demo.sqlite3 approve PROPOSAL_ID --as-of 2026-12-14T09:00:00+09:00
python -m opportunity_os.plan --db outputs/planning-demo.sqlite3 markdown --profile demo-student --opportunity demo-vision --output outputs/demo-plan.md
python -m opportunity_os.plan --db outputs/planning-demo.sqlite3 audit --output outputs/demo-audit.jsonl
```

For reproducible offline decomposition, replace `--local` with `--tasks data/examples/planning-tasks.json`. An exact event cannot be processed twice; use a fresh database path when repeating the full demo. Approval verifies the saved proposal against current profile, opportunity, other confirmed plans and base plan revision inside the same SQLite transaction. Rejection leaves the confirmed plan unchanged and warns if it may no longer meet current conditions. Markdown and JSONL exports are separately generated from SQLite; the database, not the export file, is authoritative.

The task scheduler uses indivisible tasks and a deterministic first-fit strategy, verifies requirements indices, prerequisites, deadlines, explicit availability and protected intervals, other confirmed plans, and total available minutes when specified. An inability to find a schedule is **not proof** that no schedule exists. Model-generated estimates and requirement-to-task mappings require human review; matching indices cannot establish semantic completeness. Updated opportunities must be saved and screened as new versions before a replan proposal; event patches are not automatically applied. Completed-task tracking and automatic event-to-replan orchestration are not implemented, and replanning a started plan is deliberately blocked. The structured audit includes successful screening and plan transitions; it is not a complete model trace and failed/rolled-back operations are not recorded. The approval path is a direct CLI/SQLite transition; the separate LangGraph interrupt demo remains a PoC.

## Structure

- opportunity_os/: local screening, Deep Agents integration, approval PoC and fixture loading.
- data/: public contest snapshot, synthetic examples, and fixed evaluation specification in data/evaluation/.
- tests/: offline validation tests.
- docs/: development milestones.
- outputs/: runtime output (ignored by Git).

## Scope

Local event replay, personalized decisions, constraint-aware planning, plan revisions, approval and audit logs are the intended MVP. No real applications, calendar writes, crawling or background server in the hackathon scope. Synthetic events must never be represented as real changes to official announcements.

Reference: https://docs.langchain.com/oss/python/deepagents/quickstart

## Synthetic evaluation

The recorded comparison and its limits are in [the result report](docs/evaluations/2026-12-13-screening.md) and [predefined protocol](data/evaluation/PROTOCOL.md). The original synthetic execution records are in `data/evaluation/results/2026-12-13-run1/`. They include 114 decision records (38 cases × 3 methods), seven deterministic safety probes, and seven steps from one stateful synthetic replay. The replay uses a stub relevance judgment; those steps are actual code execution but not actual model calls.

To reproduce with local Ollama, specify a **new** output folder:

```sh
python -m opportunity_os.evaluation --out outputs/eval-new --split all --model qwen3-coder:30b
python -m opportunity_os.safety_evaluation --output outputs/eval-new/safety.json
python -m opportunity_os.replay --output outputs/eval-new/stateful-replay.jsonl
```

The held-out cases measure screening decisions, not full planning or real user outcomes. The personalization pairs are simple, hand-authored synthetic examples; neither a high score nor passing the safety probes proves general performance or safety. The baseline runner is separate from application code. The Streamlit demo and the CLI are available for local demonstration.
