---
name: paperclip
description:
  Development workflow through Paperclip (local instance http://127.0.0.1:3100). One
  company per business, roles planner, developer, reviewer, designer and SEO/GEO,
  tickets with review and approval stages, one worktree per ticket on feature/<Ticket>,
  gate, pull request, merge after approval. Use in every Paperclip run (environment
  PAPERCLIP_RUN_ID set) and interactively as soon as development work is created,
  assigned, reviewed or finished, for "create ticket", "in Paperclip", "hand to the
  developer", "task for agents", "board", "approval", "company".
---

# Development through Paperclip

Paperclip is the tracker and the control of all development work. Decapod remains the
source for mail, appointments, people and every task that is not development. The rules
of the development standard (RULES.md) apply unchanged in Paperclip runs. The deviations
of the company stand in the instructions of every agent and in the section "Company
rules" of the development standard of every repository (here `.agents/rules.md`).

## Structure

| Level        | In Paperclip                                                                                        | Source                                                              |
| ------------ | --------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------- |
| Each company | Company                                                                                             | `paperclip/unternehmen/<slug>/unternehmen.json` in the rule package |
| Repository   | Project with a workspace on the main checkout `V:\source\<Repo>`                                    | `repos` of the company file                                         |
| Roles        | Agents `planer`, `entwickler`, `pruefer` (planner, developer, reviewer, all Claude, `claude_local`) | created by `Paperclip-Einrichten.ps1`                               |
| Operator     | Board                                                                                               | none                                                                |

Agents, instructions, skills and projects change only through the rule package
(`Sync-AgentRules.ps1` calls the setup). The next sync overwrites changes to managed
fields made in the Paperclip interface.

## Flow of a ticket

1. The **planner** splits a goal or an order of the operator into tickets: one ticket
   per bounded result, in the project of the affected repository, with acceptance
   criteria and the gate that proves it. Code tickets get the execution policy `review`
   (reviewer) and then `approval` (board) on creation, see below. Unclear requirements
   are asked as a question to the board in the ticket, never guessed.
2. The **developer** takes the ticket (checkout through the skill `paperclip`).
   Paperclip creates a worktree under `V:\paperclip\worktrees\<Repo>\` on the branch
   `feature/<Ticket>`, branched from the current state of the default branch. The
   developer works only in this worktree (`PAPERCLIP_WORKSPACE_CWD`), follows
   `dev-standard` and the domain skill, runs `tools/gates/check.py` and
   `tools/gates/odoo_tests.py` (otherwise the default gate), commits only own files,
   pushes the branch and opens the pull request (`gh pr create`, the text ends with the
   attribution line). Nothing is merged yet. A comment gives the PR link, the gate
   result in numbers, the changed files and open points. Then the status becomes `done`,
   which hands over to the review automatically.
3. The **reviewer** checks read only in a separate lane: the diff of the pull request,
   the rules (core rules, company rules, architecture), tests and the gate output from
   the comment. The decision is always one single `PATCH /api/issues/{id}` with
   `comment`: `{"status":"done","comment":"Review: approved, …"}` or
   `{"status":"in_progress","comment":"Review: rework, file:line …"}`. The reviewer
   changes no code and starts no full builds.
4. The **board** (operator) decides the same way through `PATCH` with `comment`.
   Surfaces (UI) come into the ticket with direct links and a self acceptance note.
5. **Merge:** after approval the ticket is `done` and Paperclip wakes nobody anymore.
   The board merges the pull request itself or creates a merge ticket for the developer
   (without execution policy): wait for the gate to be green,
   `gh pr merge --merge --delete-branch`, comment. Paperclip removes the worktree on
   archiving.

Execution policy when creating a code ticket (REST,
`POST /api/companies/{companyId}/issues`). The board participant is the board user of
the instance, before the board takeover it is `local-board`.

```json
{
  "title": "…",
  "description": "…",
  "projectId": "…",
  "assigneeAgentId": "<developer agent id>",
  "executionPolicy": {
    "mode": "normal",
    "commentRequired": true,
    "stages": [
      {
        "type": "review",
        "participants": [{"type": "agent", "agentId": "<reviewer agent id>"}]
      },
      {"type": "approval", "participants": [{"type": "user", "userId": "local-board"}]}
    ]
  }
}
```

`GET /api/companies/{companyId}/agents` and `/projects` return the ids of the agents and
projects.

## Rules in Paperclip runs

- **No questions through dialogs.** No `AskUserQuestion`, no plan mode, because the run
  has nobody on the other side. A question to the operator is a ticket comment with
  status `blocked`. A decision with effect is an approval
  (`POST /api/companies/{companyId}/approvals`). The guard `guard-paperclip.mjs`
  enforces this.
- **No own orchestration.** No OMC loops (`autopilot`, `ralph`, `ultragoal`, `team`,
  `self-improve`, `deep-interview`, `ralplan`) and no own schedules (`CronCreate`,
  `ScheduleWakeup`, `RemoteTrigger`). Assigning and resuming is the job of Paperclip.
  Within a run `plan`, `execute`, `verify`, `review` and at most three subagents stay
  allowed.
- **Write only in your own workspace.** A run never writes under `V:\source` (main
  checkouts), not even through the shell. Code search still uses `search_code` on the
  main checkout, reading happens in the worktree.
- **Never create worktrees.** Only Paperclip creates worktrees (guard
  `guard-worktree.ps1`).
- **External effects only with approval.** Rollout to production, updates to customers,
  mail, publications and changes in customer systems need an approval with the exact
  content first and run only after `approved`.
- **One run, one result.** A comment at the end of every run (mandatory in Paperclip)
  says what is done, the gate with numbers and what is open. Never claim what was not
  seen.
- **Docker:** on the workstation Docker runs only the PostgreSQL container of the gate,
  which the gate removes after every run.

## Interactive (operator in Claude Code or Codex)

When the operator works in a session, it may work directly in the main checkout (process
per task in RULES.md). Everything agents shall do without the operator becomes a ticket.

- Longer development work is created as a ticket instead of being done in the session
  when the operator wants it or it shall run in parallel. Determine company and project
  through the repository (block "Company" in `CLAUDE.md`), then
  `paperclipai issue create -C <companyId> --project-id <projectId> --title … --description …`
  or REST as above.
- Interface: [Paperclip](http://127.0.0.1:3100). CLI:
  `node ~/.agents/tools/paperclip/cli/node_modules/paperclipai/dist/index.js` with the
  Node from `~/.agents/tools/paperclip/node-*` (called through
  `~/.agents/tools/paperclip/paperclip.ps1`).
- Never run
  `paperclipai update|upgrade|install|uninstall|onboard|configure|service|worktree:*`.
  Version and settings are managed by `Sync-AgentRules.ps1` (`paperclip/version.json` in
  the rule package).
