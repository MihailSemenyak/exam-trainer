---
name: exam-workflow
description: Develop and review the Exam Trainer laboratory project in setup, vibe or SDD mode; maintain actual verification evidence and keep the two implementations independent.
---

# Exam workflow

Identify the active track from the user's task and working directory. When the
track is ambiguous, ask before changing application behavior; environment and
harness checks can proceed independently.

Read the root AGENTS.md and the active track's instructions. Use exam-harness MCP
list_documents and project_status, then read the relevant allowed documents.
If MCP is unavailable, state that fact and read those files directly; do not claim
an MCP call occurred.

- setup: configure and verify the harness. Do not start application implementation
  unless requested. Distinguish protocol tests from LLM invocation evidence.
- vibe: iterate from docs/product-brief.md without a full upfront SDD specification.
  Record actual prompts, review findings, fixes and checks in docs/vibe-report.md.
- sdd: work only from the shared brief and SDD artifacts. Do not consult the vibe
  implementation, its report or prior implementation history. Review spec before
  plan, plan before tasks, and tasks before implementation. Missing artifacts are
  work to complete, not assumed approval or evidence of completion.

For behavior changes, check acceptance scenarios, access control, repeated
requests and data persistence. For SDD cache changes, verify invalidation after
commit including admin writes. Use harness/check.py for the active track; an
unimplemented app or unavailable Docker is BLOCKED, never PASS.

Report what changed, actual checks, review findings and remaining limitations.
Record evidence without secrets. Do not invent model IDs, timings, human review,
agent transcripts or commits. Do not launch extra agent sessions unless requested.
