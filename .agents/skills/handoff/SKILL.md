---
name: handoff
description: >-
  Creates or updates a compact, resumable session handoff document (both
  HANDOFF.md in the workspace root and a user-facing handoff.md artifact) when
  the user asks for a handoff or when the quota hook injects a
  "QUOTA HANDOFF REQUIRED" notice before a 5-hour or weekly limit runs out.
---

# Session Handoff Skill

Use this skill to save a clean resume point before hitting a 5-hour or weekly
quota limit, switching between laptop and mobile/GitHub, or pausing a session.

## Rules

- Do **not** start new feature work or large refactors when triggered by a quota
  handoff notice. Finish writing the handoff cleanly and stop.
- Never include `.env` values, API keys, tokens, secrets, or uploaded document
  contents in the handoff (per `AGENTS.md`).
- Report test results honestly (exact command, pass/fail/skipped counts, or
  "not run").

## Output Targets (Write Both)

1. **Workspace file:** `HANDOFF.md` at the repository root (for instant resume
   on laptop or Mobile Remote Connect).
2. **User-facing artifact:** `handoff.md` in the conversation artifact directory
   (with `UserFacing: true`, `RequestFeedback: false`), so it is immediately
   readable in the Mobile Antigravity App Artifacts panel even if `HANDOFF.md`
   is gitignored.
3. **Optional GitHub sync:** If running inside a GitHub Hosted Remote Agent (or
   if the user says they are switching between GitHub and laptop), ask for
   approval before force-adding/committing `HANDOFF.md` to their working branch.
   Never push automatically.

## Required Template

```markdown
# Session Handoff

- **Updated:** <ISO timestamp>
- **Trigger:** <Manual | 5-hour quota (bucket %, reset time) | Weekly quota (bucket %, reset time)>
- **Branch / Last Commit:** `<branch>` (`<short hash> <subject>`)

## Current Project State
- **Active Module:** <Career Dashboard | AI Career Analyzer | Career AI Agent | Tooling>
- **Active Step & Requirement IDs:** <e.g., Step 3 (REQ-...) — in progress / waiting for "next">
- **Approved / Completed Steps:** <short list>

## Completed This Session
- <verified change 1>
- <verified change 2>

## Files Modified / Created
- `<relative/path>` — <short note>

## Verification Status
- Command: `<exact test command>`
- Result: <passed / failed / skipped / not run>

## Open Decisions & Blockers
- <question waiting on user, or "None">

## Exact Next Step
<One concrete next step.>

## Resume Prompt (Copy/Paste)
> Read `HANDOFF.md` (and `HANDOFF.auto.md` if present), check `git status`, and continue from "Exact Next Step".

## Privacy Check
- Confirmed no `.env` values, secrets, tokens, or uploaded document contents are included.
```

## After Writing

Reply briefly with clickable links to both `HANDOFF.md` and the `handoff.md`
artifact, plus the one-line resume prompt. Wait for the user (or quota reset).
