# openems-odoo

The Odoo addon `openems`, which makes Odoo the metadata provider of the OpenEMS backend:
devices (edges) with their API keys, users and roles, the registration of users and the
setup protocol. The OpenEMS backend reads and writes its data through XML-RPC and reads
the table `openems_device` directly.

The addon runs on Odoo 20.0 on the branch `20.0`, which the Odoo repositories that use
it pin and deploy and which is the default branch on GitHub. `<fork>` stands for the
remote of the fork where all work goes, the one the local branch `20.0` tracks, and
`<upstream>` for the remote of `OpenEMS/odoo-openems` on Odoo 18.0, whatever they are
called in a checkout. Push only to `<fork>`.

| Read                                       | When                                    |
| ------------------------------------------ | --------------------------------------- |
| [README.md](README.md)                     | What the addon offers, local setup      |
| [.agents/rules.md](.agents/rules.md)       | Development standard for agents, always |
| [docs/development.md](docs/development.md) | Setup, gate, tests, translations        |

Skills in `.agents/skills/`: `dev-standard` as the entry point for every piece of work,
`odoo-addon` for changes of the addon and `odoo-tests` for the gate and the tests.

### Commands

```bash
python tools/gates/check.py          # before every commit: pre-commit, manifests
python tools/gates/odoo_tests.py     # once before the pull request, on the final state
python tools/gates/odoo_test_env.py  # the local Odoo 20.0 test environment of odoo_tests.py
```

Both gate scripts exit 0 green, 1 red, 2 environment error. On Windows run them with
`py` when the Python of the Microsoft Store comes first on PATH, which they refuse.
`check.py` runs single steps by name. `odoo_tests.py` needs the local test environment
(`docs/development.md`, section Gates), tests the addon when the diff against
`<fork>/20.0` reaches it and takes several minutes, so run it in the background.

### Branches

`20.0` contains `<upstream>/18.0` in full. Every fix and feature of the addon stays open to
a pull request on `OpenEMS/odoo-openems`, so it starts from upstream whenever the code
it changes exists there.

- A change that applies to the code of `<upstream>/18.0` starts on `fix/<name>` or
  `feature/<name>`, cut from `<upstream>/18.0`. This upstream branch holds only that change
  and its tests, in the code style of upstream and with its terms in `openems/i18n`. It
  never merges `<fork>/20.0` or any other code of the fork. Once the integration branch
  has merged it, its commits are never rebased or squashed, so that upstream and the
  fork receive the same commits.
- The integration branch `fix/<name>-20.0`, cut from `<fork>/20.0`, merges the upstream
  branch and brings the change into the fork. It resolves the conflicts with the code of
  the fork, ports the change to Odoo 20.0, raises the manifest version with the
  migration script and runs the gate, since upstream has neither the versions of the
  fork nor the gate.
- A change that builds only on code of the fork, such as the brands, the port to Odoo
  20.0, the gate, the agent rules or the documentation, starts on `feature/<name>`,
  `fix/<name>` or `chore/<name>` cut from `<fork>/20.0`.
- The upstream branch is pushed to `<fork>` and stays there until upstream has merged or
  declined it. Upstream takes pull requests only from a fork on GitHub, so where
  `<fork>` is none, offering the branch upstream is up to the operator.

### Always

- Write everything in English: code, labels, comments, tests, logs, scripts, docs,
  commits, branches. German exists only in `openems/i18n/de.po` and in the German mail
  texts and setup protocol values that come from upstream.
- Translate every new or changed term in `openems/i18n/openems.pot` and
  `openems/i18n/de.po` in the same change.
- Raise the manifest version with every change that users notice in any way, and always
  with a migration script, on the branch that goes into `20.0`.
- Check every framework call that is new to the code against the source of its series on
  `raw.githubusercontent.com/odoo/odoo/<series>`: 18.0 on an upstream branch, 20.0 on
  every other.
- Run `python tools/gates/check.py` before every commit. Run
  `python tools/gates/odoo_tests.py` once, on the final state of the branch right before
  the pull request, never in between. While developing, test with `--addons openems`. A
  change is done only when both are green. GitHub Actions are never used. A change that
  touches only documentation, agent rules, comments or message texts runs pre-commit
  instead, plus `python tools/gates/check.py manifests` when it touches `tools/gates/`.
- Say which checks ran and which were not checked, Hoot tests above all.
- Show every change to the user interface with screenshots: in every summary of finished
  work and above all in the pull request.
- Start each piece of work on the branch the section Branches names, and bring it into
  `20.0` only through a pull request on `<fork>`, never by a local merge into `20.0` or
  a push to it. Before the pull request, commit everything, merge the newest
  `<fork>/20.0` into the branch the pull request comes from, since other sessions merge
  in between, and run `check.py` until it is green. Then a code review in a separate
  lane reads the diff against `<fork>/20.0`: `/code-review` or a fresh subagent in
  Claude Code, also for a change made in Codex, never the session that wrote the change.
  Its findings are fixed with `check.py` green again, and only then `odoo_tests.py`
  runs, which refuses any state that is not committed and up to date. This order keeps
  the long gate to one run. The review reports each finding on its own with its
  severity, the file and line, the failure it causes and a suggested fix, so that any
  finding can later become a task of its own. The pull request states the result of the
  review, and every finding is fixed, answered or named as left open. The description of
  the pull request also states the result of each step of `check.py` and of
  `odoo_tests.py`, the addons it tested and why, and the commit they ran on. When `20.0`
  moves on before the merge, merge it again and run `odoo_tests.py` again. A pull
  request is merged as a merge commit (`gh pr merge --merge --delete-branch`) and only
  while both gates are green on its newest commit, run by an agent, since there is no
  CI, and after that review. Use a worktree of the main checkout, never a clone, when
  other sessions share the checkout, and never touch their uncommitted changes.
- Clean up as soon as the work is done, at the latest right after the pull request is
  merged or the work is dropped: remove your worktree with `git worktree remove`, delete
  your merged branches locally and on `<fork>` except an upstream branch that upstream has
  not yet merged or declined, and remove every container, volume, filestore and build
  output that the work created. After a gate run
  `docker ps -a --filter label=openems-odoo.gate` is empty. Keep only what the next run
  reuses: the caches under `%LOCALAPPDATA%\odoo-20.0` and the PostgreSQL image of the
  gate. Nothing of the work may be left for the operator to clean up. This is the one
  place that says what cleaning up means. The skills and the development standard point
  here.
- Write commit messages as one English sentence in the imperative, for example
  `Keep the API key of a device when its user is archived`. Published history is never
  rewritten, its older German messages stay.
- Present a short plan first and wait for the OK. Ask when a source contradicts the task
  instead of deviating silently.
- Build only what the current task needs. Delete dead code.

### Ask first

- Committing, pushing, opening a pull request and merging it.
- Changing a pin or a source in `tools/gates/oca-addons.json`.
- Renaming or removing a model, a field, an XML id or a column of `openems.device`. They
  are contracts with the OpenEMS backend and with the Odoo repositories that use the
  addon.
- Adding or removing a dependency of the addon.

### Never

- Commit working documents to the repository: drafts, plans, step lists, status notes,
  session notes. Only architecture and development documentation belongs here.
- Write hostnames, IP addresses, ports of real servers or secrets into repository files.
- Push to any remote other than `<fork>`.
- Offer a branch to `OpenEMS/odoo-openems` yourself. Only the operator does that, since
  a pull request there notifies people outside the company.
- Change OCA addon code here. Change it in its fork and raise the pin.
- Edit mail templates in the Odoo web editor. Every upgrade rewrites them from XML.
- Write `groups_id` outside an upstream branch. Users carry their groups in `group_ids`
  since Odoo 19.
- Build ahead of a future need: no speculative abstractions, unused parameters, settings
  nobody sets or empty models kept "for later".

### Comments

A comment explains why the code looks the way it does: the decision, the constraint or
the non obvious context. It must make sense without the session, chat, ticket or review
that produced it. No work in progress notes, no addressing the user or a reviewer, no
change or port history ("Odoo 20: ...", "new in this refactor"), no TODO or FIXME.
Comments and docs are full sentences without dashes as punctuation and without
semicolons. If a comment has no real value, delete it.

```python
# Bad: narrates the change and restates the code.
# Fixed: now stores the PDF in raw.
values["raw"] = pdf

# Good: explains why the code looks unusual.
# ir.attachment drops an unknown datas without error, so the mail would carry an empty PDF.
values["raw"] = pdf
```

Never name an ADR by its number outside `docs/` and the agent rules: not in comments,
docstrings, messages, logs, manifests, addon READMEs, data files, translations or
anything written into a database, such as the description of a record. A number means
nothing to the reader there and points to another decision in another repository. Nor
point to a decision in words, such as "as decided" or "as agreed". Everything was
decided at some point, so such a phrase tells nothing. State the reason itself instead.

### Development standard

Read and follow the development standard for agents in `.agents/rules.md`. The rules of
this file take precedence over it.

@.agents/rules.md
