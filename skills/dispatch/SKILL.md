---
name: dispatch
description: >
  Dispatch one skill across owned repos: one background subagent per repo or
  per issue, each in its own worktree. Use when the user, or a schedule they
  set, asks to dispatch improve, improve-codebase-architecture, triage or
  issue-to-pr over an owner, a repo, or a list of issues.
argument-hint: "<owner | owner/repo | owner/repo#N ... | gitlab.com/group[/repo[#N]] ...> <skill> [skill args] [--parallel N] [--max N] [--max-per-repo N] [--dry-run]"
model: {{model:judgment}}
effort: {{effort:judgment}}
---

# Dispatch

Dispatch is a driver. One run takes one **scope**, one **skill** and its arguments, and runs that skill once per **target**, unattended. The skills hand work to each other through issue labels, not through dispatch:

| Run | Target | Selected | Leaves behind |
|---|---|---|---|
| `dispatch <scope> improve` | repo | every repo in scope | issues labelled `source:improve` and `needs-triage` |
| `dispatch <scope> improve-codebase-architecture` | repo | every repo in scope | issues labelled `source:architecture` and `needs-triage` |
| `dispatch <scope> triage` | repo | repos with an open issue that is unlabelled, `needs-triage`, or `needs-info` with a reply since triage | each issue moved to `ready-for-agent`, `ready-for-human`, `needs-info` or `wontfix` |
| `dispatch <scope> issue-to-pr` | issue | open `ready-for-agent` issues, see step 2 | one reviewed, open pull request per issue |

Each run is a single stage, so each stage gets its own schedule. A person steps in by changing a label. Dispatch keeps no state between runs: the labels are the state. The dispatcher's own decisions, such as answering a subagent's question, are `judgment` work. The frontmatter puts dispatch's first turn on it, and later turns, which start when a subagent reports, run on the session's model: start a dispatch session on a `judgment` choice. A run ends with its summary. It never waits inside the conversation for a dependency, a merge or a release: the summary names the run to schedule next, and that run selects what has landed by then.

A scope is an owner, a repo, or, for `issue-to-pr` only, a list of issues written `<repo>#N`. Each is written by its **full name**, the form the owned-remotes file uses:

- **GitHub:** `owner` or `owner/repo`. A leading `github.com/` is allowed and dropped.
- **GitLab:** `<host>/<group>` or `<host>/<group>/<repo>`, subgroups included, such as `gitlab.com/acme/tools/parser`.

A name without a host always means GitHub, so one with three or more parts and no host names nothing: stop and ask for the host. An issue list names its targets itself, so step 2 checks each named issue instead of searching. Its repos are the repos those issues live in.

Arguments:

- `--parallel N`: subagents running at once. Default 3.
- `--max N`: targets per run. Default 10. A selection larger than `--max` keeps the first N in step 2's order and names the rest in the summary.
- `--max-per-repo N`: claimed issues a repo may hold, for `issue-to-pr`. Default 10. Step 2's stop rule counts against it.
- `--dry-run`: run steps 0 to 2 and stop, writing nothing. It prints the targets, and every write a real run would make in steps 2 and 3: stale claims cleared, issues handed back for a failed dependency, labels created.
- Anything else after the skill name passes through to the skill, for example `quick` or `modernize` for `improve`.

This file says "pull request" for a GitLab merge request too.

## 0. Resolve the forge and check ownership

Every command that reads or writes a forge comes from one reference file. A repo's host names it, so an issue list can need both:

- `github.com`, or no host → [references/github.md](references/github.md)
- a host for which `glab auth status --hostname <host>` succeeds → [references/gitlab.md](references/gitlab.md)

Any other host stops here with that reason. Read the file before you go on. Its sections carry the names this file refers to in bold.

Dispatch runs only on owned remotes, as the global instructions define them. Read the owned-remotes file (on Claude Code, `${CLAUDE_CONFIG_DIR:-~/.claude}/rules/owned-remotes.md`). Each repo in scope must match an entry. An entry marked `(private)` needs the repo to be private by the **Visibility** command.

The owned-remote rules cover every write the four skills make: issues, comments, labels, branches they create, and pull requests. Merging and everything else those rules hold back stays with the user. Invoking dispatch, by hand or from a schedule the user set, also grants one write those rules leave out: creating the missing labels of step 3's label set.

**Done when** the forge's reference file is in context, and every repo in scope is owned or listed as refused. A scope with no owned repo stops here, and the summary says why.

## 1. List the repos

For a repo, or an issue list's repos, read each one with **One repo**. For an owner or a group, use **All repos**. Both give the default branch, the visibility and the time of the last activity. Archived repos are left out, and so are forks, because their issues live upstream.

## 2. Select targets

Repo targets come from the table above. For `triage`, a repo qualifies when **Triage candidates** returns an unlabelled or a `needs-triage` issue, or when an open `needs-info` issue has a reply since triage: its newest comment does not start with an attribution line. An attribution line starts with `> *` and holds ` on behalf of `, as the global instructions define it. Older comments start with `> *This was generated by AI`, which counts too. Triage works exactly these issues, so a repo with none of them gets no labels and no subagent.

Issue targets for `issue-to-pr` come from **Ready issues**, per repo: open, labelled `ready-for-agent`, with no assignee and no `agent:claimed`. An assignee means a person has claimed the issue. Drop an issue that an open pull request closes, by **Work in flight**.

**Named issues.** For an issue-list scope, read each issue with **One issue**. It must pass what **Ready issues** filters on. Then it takes the in-flight check, the dependency check and the stop rule below like a searched issue. A named issue that fails one is skipped with that reason; the run takes no other issue in its place.

**Dependencies.** An issue's **Depends on** line lists what must land first, as `#N` in the same repo or `<full name>#N` in another. On GitLab, `#N` is an issue and `!N` a merge request, `group/repo#N` without a host is on the same instance, and the two are numbered separately. Read it from the body. The line appears as `**Depends on:** x` and as a list item `- **Depends on**: x`: match the words anywhere in a line. A later triage comment that restates the line replaces it, and the newest such comment wins. Read the **Base** line the same way. Look up each entry with **Dependency state** of the forge the entry is on. It says what counts as landed:

- Every dependency has landed, as a completed issue or a merged pull request: the issue is selectable.
- A dependency is still open: skip the issue as waiting on it. It becomes selectable on the first run after the dependency lands. The exception is an issue for which the caller names a **stack base**, as the `maintain` skill does: it is selectable, and its run gets that branch as its base.
- A dependency closed any other way, such as a rejected issue, a duplicate, or a pull request closed unmerged, did not land: swap the issue's `ready-for-agent` for `ready-for-human`, and comment which dependency failed. The comment starts with your attribution line, with the activity `running dispatch`.

**Stop rule.** A repo holds at most `--max-per-repo` claimed issues. First clear stale claims. A claim is stale when it is more than 24 hours old and no open pull request names the issue: the run that made it died. Its age is the newest entry of **Claim age**. Remove its `agent:claimed` label and report it; the issue is selectable again on the next run. A younger claim may belong to a run that is still working, in this session or another, or one paused by a usage limit: leave it. Then count the repo's remaining open issues labelled `agent:claimed`, and select at most `--max-per-repo` minus that count from the repo this run.

Order repo targets by their last activity, most recent first, and issue targets by their creation, oldest first. Named issues keep the order the list gives them. Then apply `--max`.

**Done when** every selected target is listed with its repo, and every skipped repo and skipped named issue has a reason.

## 3. Prepare each target

### Labels

Only a repo with a selected target gets labels, so a scope of many quiet repos costs no writes. Make sure each such repo has the label set below. Read its labels and create each missing one with the commands of **Labels**, which also says how names compare. Leave existing labels as they are: no edits, no deletes.

| Label | Color | Description |
|---|---|---|
| `needs-triage` | `FBCA04` | Waiting for triage |
| `needs-info` | `D876E3` | Waiting on the reporter |
| `ready-for-agent` | `0E8A16` | Fully specified, an agent can take it |
| `ready-for-human` | `1D76DB` | Needs a person's decision or work |
| `wontfix` | `FFFFFF` | Will not be worked on |
| `bug` | `D73A4A` | Something is broken |
| `enhancement` | `A2EEEF` | New feature or improvement |
| `source:improve` | `C5DEF5` | Filed by the improve skill |
| `source:architecture` | `C5DEF5` | Filed by the improve-codebase-architecture skill |
| `agent:claimed` | `5319E7` | An agent is working on it |
| `area:security` | `BFD4F2` | Security |
| `area:perf` | `BFD4F2` | Performance |
| `area:tests` | `BFD4F2` | Test coverage |
| `area:tech-debt` | `BFD4F2` | Tech debt |
| `area:migration` | `BFD4F2` | Dependencies and migrations |
| `area:dx` | `BFD4F2` | Developer experience and tooling |
| `area:docs` | `BFD4F2` | Documentation |

A repo where label creation fails is skipped for this run, with the error in the summary. Label every repo before claiming any issue.

### Working copies

Each target gets a clone in the dispatch cache, at `~/.cache/dispatch/repos/<full name>`: `repos/acme/parser` for a GitHub repo, `repos/gitlab.com/acme/tools/parser` for a GitLab one. Clone the repo the first time it is needed. Before the first subagent starts, run `git fetch origin` in every clone under `~/.cache/dispatch/repos/`, not only the targets': a run reads sibling clones too, such as a conformance repo, and the preamble tells it every clone is fetched.

- **Repo target:** `git worktree add --detach ~/.cache/dispatch/worktrees/<run>/<full name> origin/<default>`. `<run>` is the run's start time as `YYYYmmdd-HHMMSS`.
- **Issue target:** first claim it by adding `agent:claimed` with **Change labels**. Read the labels back with **One issue**. If the claim is missing, drop the target. `issue-to-pr` cuts its own worktree from the cache clone, at `~/.cache/dispatch/worktrees/<run>/<full name>-<n>`.

## 4. Spawn the subagents

Read [references/preamble.md](references/preamble.md), fill it for the target, and start one background `general-purpose` subagent with it. Choose its model and effort from its task kind's row in the Models section of your instructions: `audit` for `improve` and `improve-codebase-architecture`, `judgment` for `triage`, and `implement` for `issue-to-pr`. When you start a subagent, print one line with the target, the model and effort you chose, and the reason. Size each `issue-to-pr` target by its issue. A plan rated Risk HIGH or Effort L, or an issue that changes a stored format or a public API, takes a stronger choice. A plan rated Effort S and Risk LOW, or a docs or config change, takes a smaller one. Context you add beyond the preamble states facts, verification limits, the outcome the reporter needs after the fix, and the user's preference between the issue's alternatives, or that there is none. A question the user asked is not a preference. When a repo has several targets in one run, the last in step 2's order carries the version bump: tell the others to leave it out and to name that merge order in their request. A target that runs a toolchain its own files trigger no rules for, such as a conformance repo that runs a Julia and a Python package, gets the path of that language's rules file to read. Each fact about another package or repo cites the code you read for it: the caller's real call path, the real symbol path, and for a claim that something is absent, the search that found nothing. A pull request or issue title is not that evidence. The same holds for an issue you write for a run. The run's step 4 picks the direction. The skill directory it names is the installed one, on Claude Code `${CLAUDE_CONFIG_DIR:-~/.claude}/skills/<skill>`. The four skills are user-invoked, so the subagent reads the file rather than invoking the skill, as `issue-to-pr` does with `review-loop`. Keep `--parallel` running. When one finishes, start the next.

A subagent can't ask the user, so a question comes back as a `QUESTION:` block in its report. Answer it with `SendMessage` to that subagent, but only from a source you can cite:

- the skill's own dispatched-run section or its stated defaults
- the target repo's `AGENTS.md`, `CLAUDE.md`, ADRs or docs
- this file

When no source settles it, reply `No answer. Take your skill's dispatched fallback.` A question about design, scope, or what the user wants always gets that reply: those decisions belong to a person, and the fallback routes them to `ready-for-human`. Give each target at most two answered questions. On a third, reply with the fallback.

When you change a claimed issue while its run is working, send the change to that subagent with `SendMessage`: it read the issue when it started. A subagent stopped by a usage limit has not failed. Once the limit resets, check what it already pushed or posted, then resume it with `SendMessage`.

An `issue-to-pr` report is unfinished when its `REVIEW` line says `not run`, or its `CI` line names a job that failed or has not finished: send that run back to its step 8 with `SendMessage`.

**Done when** every target has a final report, or has been marked failed with the reason.

## 5. Summarize

Write the summary to `~/.cache/dispatch/runs/<run>.md` and print it. List:

- refused repos, skipped repos, skipped named issues, and the labels created in each repo
- each target's status, the model and effort it ran on, and the URLs of the issues, comments and pull requests it wrote
- for `issue-to-pr`, a table with one row per pull request: the pull request, its issue, the implementer's model and effort, each review round's reviewer, how the review stopped, and the `CI` line
- every proposal a subagent reported: problems found outside its task. These are the user's to file or drop, so list them and file nothing.
- issues waiting on dependencies, each with what it waits on, and issues handed back because a dependency failed
- stale claims cleared, and targets cut by `--max`
- the run to schedule next, when issues wait on a dependency or claims are still open
- each decision the user has to make, in the subagents' `QUESTION:` form: the context, the options with their cost, and a recommendation

Then remove the repo-target worktrees with `git worktree remove`. Leave `issue-to-pr` worktrees on disk: its hand-back names them.
