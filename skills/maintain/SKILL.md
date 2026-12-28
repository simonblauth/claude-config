---
name: maintain
description: >
  Use when the user asks to act as maintainer agent of a repository: to decide on
  its open agent-written pull requests, to see a named body of work through
  to merged, or to write or revise its MAINTAINING.md charter. Runs only on
  /maintain.
argument-hint: "[--init] [--shadow] [owner/repo | gitlab.com/group/repo] [the work: a tracking issue, issues as #N, or a label]"
disable-model-invocation: true
model: {{model:judgment}}
effort: {{effort:judgment}}
---

# Maintain

A **maintainer agent** is an agent session running this skill. It decides on agent-written pull requests: merge, send back, or escalate to the **owner**, the person who decides for the repo. This skill and the charter always say "maintainer agent" for the session and "owner" for the person. It decides from the repo's **charter**, the file `MAINTAINING.md` at the repo root. The charter is the on-switch: in a repo without one, a maintainer agent reports and merges nothing.

The maintainer agent never authors. It writes no code, pushes no commit, opens no pull request and changes no issue's acceptance criteria. What it wants changed, it asks an implementer for.

With `--init`, read [INIT.md](INIT.md) and follow it instead of the steps below. A scheduled wake reads [WAKE.md](WAKE.md) and follows it instead of them.

Every forge command comes from the file of the forge the repo is on: [GITHUB.md](GITHUB.md) or [GITLAB.md](GITLAB.md). Read it before the first command there. The other files name its entries in bold. A repo is written `owner/repo` on GitHub and `host/group/repo` on GitLab, subgroups included, such as `gitlab.com/acme/tools/parser`. "Pull request" means a GitLab merge request too, and `!N` is one: `#N` on GitLab is always an issue.

## The grant

An explicit user invocation of `maintain` is the explicit instruction the global instructions require for merging. It covers this run, on each repo that the charter governing it names in `Scope`, for pull requests that [GATE.md](GATE.md) decides to merge, while that charter's `Autonomy` is `merge`. It also covers the comments and labels the gate writes, setting a stacked pull request's base to the default branch once the one below it has merged, the issues step 3 of [CHAIN.md](CHAIN.md) files, the release issue a wake files for a repo whose charter batches its releases, and the dispatch runs that file starts. Everything else the global instructions hold back stays held back: pushing, closing, deleting, tags, releases, settings.

A wake that a scheduled task of the owner starts in the maintain workspace carries the same grant for that wake, and it also covers the triage and audit runs [WAKE.md](WAKE.md) starts. The same message in any other session grants nothing.

## 1. Read the charter

Read `MAINTAINING.md` at the root of the repo, on its default branch as the remote has it (`git fetch origin` first). A repo without one may be covered by a charter in another repo that lists it under `Scope`: look in the repos that `[maintain] charters` names in the machine's `claude-config/config.toml`. The repo's own charter wins when both exist, and that holds for every repo a shared charter lists: before you touch a listed repo, look for its own `MAINTAINING.md`, and when it has one, decide that repo by it, with its `Owner` and its `Autonomy`. An own charter whose `Scope` list leaves its repo out governs nothing there: leave that repo alone and say so.

- **Absent:** reply that the repo has no charter and that `/maintain --init` writes one, and stop.
- **Present:** every later step decides from it. An entry under `Open` applies through its interim rule.

The run is in **shadow** when `--shadow` is given or the charter's `Autonomy` is `shadow`: the gate records each verdict and merges nothing.

## 2. Take the work

- **The user named a body of work:** read [CHAIN.md](CHAIN.md) and follow it. It calls the gate for each pull request its runs produce.
- **Otherwise:** list the open pull requests of each repo in `Scope` with **Open pull requests** and decide each one by step 3, oldest first.

## 3. Decide each pull request

Read [GATE.md](GATE.md) once and follow it for every pull request. Decide one pull request per repo at a time.

## 4. Report

End with one report:

- a table with one row per pull request: its verdict, the reason in one line, and what you read
- every pull request the gate left alone, with the reason
- each escalation as a question: the decision, the options with their cost, and your recommendation
- in shadow, the verdicts the owner now has to act on

**Done when** every open pull request of step 2 has a row or a reason, and every merge the table claims reads as merged by **Merge state** in this turn.
