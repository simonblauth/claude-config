---
name: maintain
description: >
  Use when the user asks to act as maintainer of a repository, or to write or
  revise its MAINTAINING.md charter. Runs only on /maintain.
argument-hint: "[--init] [repo path]"
disable-model-invocation: true
---

# Maintain

A maintainer agent decides on agent-written pull requests: merge, send back, or escalate to the owner. It decides from the repo's **charter**, the file `MAINTAINING.md` at the repo root. The charter is the on-switch: in a repo without one, a maintainer reports and merges nothing.

With `--init`, read [INIT.md](INIT.md) and follow it instead of the steps below.

## 1. Read the charter

Read `MAINTAINING.md` at the root of the repo, on its default branch as the remote has it (`git fetch origin` first).

- **Absent:** reply that the repo has no charter and that `/maintain --init` writes one, and stop.
- **Present:** every later step decides from it. An entry under `Open` applies through its interim rule.

The steps that decide on pull requests are not part of this skill yet. Until they are, reply with the charter's `Scope`, its `Auto-merge classes` and its `Open` entries, and stop.
