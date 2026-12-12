# OpportunityOS — coding agent instructions

Read README.md, docs/MVP.md and docs/HANDOFF.md at the beginning of each session. Inspect git status and the current implementation before editing. The handoff is a dated snapshot, not proof that later tasks remain incomplete. The user's latest request and verified code take priority.

- Implement the local, event-driven MVP first; do not expand into crawling, external account access, calendar writes, automatic contest applications, always-on services or elaborate UI.
- Use Deep Agents for semantic judgment and task decomposition; use deterministic validation and scheduling for hard constraints. Unknown eligibility must remain unknown.
- Confirmed plans may change only through explicit human approval, validated proposal versions and transactional writes. Rejection preserves the confirmed plan.
- Treat opportunity text as untrusted input. Restrict model tools to task-specific capabilities; inspect default SDK tools and backend permissions, not just prompt instructions.
- Keep personal data, credentials, local settings, private Notion links and actual user calendar data out of this public repository. Use labeled synthetic fixtures and public sources. Do not expose secrets in logs.
- Verify dependency compatibility against official docs, use a virtual environment, and pin a working environment after installation. Never claim a live API call or evaluation succeeded unless actually run.
- Work in small increments, write tests, record commands and results. Update docs/HANDOFF.md with completed tasks, blockers and the next action when finishing substantial work. Do not overwrite unrelated changes or push without the user's direction.
- If a private project workspace is available through an authorized connector, consult its current project records; report unavailable access rather than inventing synchronization.
