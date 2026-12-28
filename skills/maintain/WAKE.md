# A wake

A **wake** is one unattended pass over every repo the charters cover. A scheduled task the owner set up starts it by sending the session a message that names this file. No user is present: a wake asks nobody anything and ends with a report.

Read `SKILL.md` first: what a maintainer agent is, and what its grant covers. A wake carries nothing over from the one before. What it knows comes from the observation, the charters and the labels.

Every write of a wake carries your attribution line with the activity `running maintain in a scheduled run`, also where [GATE.md](GATE.md) names a shorter one.

## 1. Observe

Every `observe` command below is `uv run --script <this skill's directory>/scripts/observe.py`, run in the session's working directory. Run `observe`. Outside the maintain workspace it refuses with `not a wake`: then the message grants nothing. Reply with that line and stop. Otherwise it prints one JSON document:

- `errors`: charters that could not be read. Carry them into the report.
- `budget`: the caps of step 4.
- `repos`: one entry per covered repo, longest unserved first. Work them in that order. An entry with `error` or `quiet: true` gets no further call. Its pull requests marked `waiting_on_owner` and its `no_version` still go into the report.

Each repo entry gives its `repo` by the name SKILL.md defines, which also says which forge file applies. Pass that name unchanged to `observe record`. The entry names its `charter` too: the repo whose `MAINTAINING.md` governs it. Read each named charter once, from that repo's default branch. A charter that covers several repos holds for each of them; an entry that starts with a repo's name holds for that repo only.

## 2. Decide the open pull requests

For each repo, take every pull request the observation marks `agent` by its `next`:

| `next` | What you do |
|---|---|
| `gate` | Decide it by [GATE.md](GATE.md). |
| `wait-owner` | It waits on the owner: it carries your question unanswered, or it sits on a closed pull request's branch and your comment already says so. Write nothing on it. It goes under "Needs you" with a link to the comment it already has. |
| `answered` | The owner answered your question, in a comment or a review. Read the answer and act on it as the owner's decision, quoting it in your comment, and remove `ready-for-human`. An answer that leaves the question open is asked again once. When the answer keeps the pull request open as it is, record `settled`. |
| `parked` | It is a draft or carries `hold`. Write nothing on it. |
| `settled` | The owner decided to keep it open as it is, and no commit came since. Write nothing on it. |
| `wait-below` | It is stacked, carries your verdict, and the pull request below it is still open. Write nothing on it. It goes under "In progress". |
| `rerun` | You sent it back and no commit came: its implementer is gone. It takes one run of step 4. Start that run yourself, because dispatch's selection skips an issue whose pull request is open: fill dispatch's preamble for `issue-to-pr` on its issue, and add that the pull request and its branch exist and that the send-back comment is the task. |

**A pull request with `below_gone: true`** was stacked on one that is no longer open. Unless it is `parked`, this replaces its `next` for this wake:

- **The lower one merged:** do what the "Stacking" part of [CHAIN.md](CHAIN.md) says for a merged lower pull request. That is its one decision of this wake. With `next: answered`, the owner's answer goes into that decision as the `answered` row says. With `next: wait-owner`, only set its base as that part says, and write nothing: its question stands.
- **The lower one was closed without a merge:** escalate, naming the closed pull request, and with `next: answered` the answer the owner gave before. A pull request with `next: wait-owner` gets that as a comment under its open question.

Then run `observe record --unstacked <repo> <number>`.

**Record each verdict that leaves a pull request open**, right after the gate's comment, in this step and in step 4: `observe record --verdict <repo> <number> <kind>`, where the kind is `sent-back`, `escalated`, `ready` for a merge verdict on a pull request that cannot merge yet, or `settled` as the `answered` row says. The record is the next wake's memory: without it that wake gates the pull request again.

Where the gate says to ask the user, a wake comments and labels instead. Where it counts earlier send-backs, count your send-back comments on the pull request. A check that is still running after 30 minutes leaves its pull request for the next wake.

## 3. Triage

For every repo with `untriaged` or `replied` issues, follow `SKILL.md` in the installed `dispatch` skill directory for `triage`, with those repos as scope. Read each triaged issue's label again when the runs report. Triage and the gate run whatever the budget of step 4 says.

Dispatch refuses a repo that is not an owned remote. A wake still decides that repo's pull requests, and names the refusal under "Needs you".

## 4. Run what is ready

The candidates are each repo's `ready` issues and the ones step 3 just made ready. The re-runs of step 2 run here too: each counts as a run under the budget below, and you start it yourself as step 2 says.

**Whose issue it is.** An issue with `requester: true` is a request: the charter's `Requesters` line covers its author. Any other issue is a report. A report is worked only when it describes behaviour the repo already promises and fails to deliver. Every other report goes to the owner: swap `ready-for-agent` for `ready-for-human`, and comment who filed it and that the charter's requesters do not include them.

**Budget.** Runs start in batches, and before each batch all of these must hold. When one fails, start nothing new for the rest of the wake, let the running work finish, and name what was left in the report.

- fewer than `max_runs` implementer runs started this wake, and fewer than `max_runs_per_repo` in that repo. Triage runs and audits do not count here.
- `observe window` exits 0
- when `respect_quota` is `true` and the session has a tool that reads its own usage status: that status is exactly `allowed`. A warning such as `allowed_warning` fails this.

Take the repos in the observation's order and each repo's candidates oldest first. **One repo is one chain:** a repo has one implementer at a time, and its next candidate starts once the pull request of the one before no longer waits on its implementer: it is merged, it carries your verdict and waits on the owner or on the pull request below it, or its implementer is gone. Finish a repo's candidates before you open a repo further down the order, while as many repos are in work as dispatch runs in parallel. A batch is therefore the next candidate of each repo in work, as far as the run counts still allow, per wake and per repo: with 1 run left it is one issue. Each chain moves on its own: a batch does not wait for the other chains, and a free run goes to the first chain that is ready for it. Resuming an implementer you sent back in this wake is no new run. Follow dispatch for `issue-to-pr` with exactly the batch as its issue-list scope, so dispatch starts nothing the budget did not allow. A candidate that dispatch's own checks drop, such as one whose pull request is already open, uses no budget: the next batch may take another in its place. Then treat the reports as steps 2 and 3 of [CHAIN.md](CHAIN.md) say: gate each pull request as it arrives, stack on an escalation, weigh the proposals and file what you keep. An issue this step files waits for the next wake's triage. A newly ready issue starts only while the budget holds.

**Batched releases.** In a repo whose entry says `releases: batched`, the "Batched releases" part of [CHAIN.md](CHAIN.md) holds for every run you start, and a wake asks for the release itself:

- A release takes a wake of its own. An entry with `release_due: true` had, at the observation, nothing else of yours in flight: no pull request you still act on, no issue to triage or work, no audit due, no release asked for. Its `unreleased` lists your pull requests merged since the repo's version last changed. When the budget has a run for it, file one issue that asks for the release: the version bump that those pull requests call for, and the changelog where the repo keeps one. Label it `ready-for-agent`, run `observe record --release <repo> <number>`, and run the issue as that repo's only candidate of this wake. In your question on its pull request, list the pull requests it releases. What this wake merges elsewhere in a repo is released by a later wake.
- File none in a repo dispatch refuses, since nothing could run it: name the repo and its `unreleased` list under "Needs you".
- An entry with `no_version: true` states no version in a file that `observe.py` reads (`VERSION_FILES`), so `release_due` stays `false` there whatever is merged. Name the repo under "Needs you" and say that its merged work is never proposed for release. The rest of its work goes on as in any other repo.
- A release the budget held back goes under "Left for the next wake".
- An entry with a `release_issue` has its release asked for, and that issue is still open. The repo takes no further candidate, and you merge nothing else there: a merge verdict on another pull request is recorded `ready` and waits for the release. The issue itself runs like any other: as a candidate while it is `ready`, and through the gate once it has a pull request. When it sits under `claimed` and no open pull request closes it, apply the staleness test of dispatch's stop rule to it and remove `agent:claimed` from a stale one, so the next wake runs it.

## 5. Audit

An audit is due where the observation says `due: true`: enough has changed since the last one. Whether the repo is settled enough to start it is your check, below. Run at most `max_audits` per wake, while the window and usage checks of step 4 hold. Start one only when its repo has no run of this wake still working and, at that moment, every open agent pull request there waits: on the owner, as `parked` or `settled`, or on the pull request below it with your verdict recorded.

Follow dispatch for `improve` (the `improve` entry) or `improve-codebase-architecture` (the `architecture` entry), one repo per audit. With `scope: changes`, add to the preamble that the audit covers the files changed between the entry's `since` commit and the default branch, and their direct callers. When the run reports, record it: `observe record --audit <kind> <repo> <sha>`, with the commit the audit's worktree was cut from. The issues an audit files wait for the next wake's triage.

## 6. Report

Run `observe record --served <repo>...` for every repo that has no `error` and nothing under "Left for the next wake", quiet ones included. Then write the report to the observation's `report` path and print it:

1. **Needs you:** each escalation as a question with its link, the options with their cost, and your recommendation. Each report handed to the owner, each `error`, each repo dispatch refused, each repo with `no_version: true`. Nothing else goes here.
2. **Changelog:** per repo, one line per merged pull request: its link and what changed for a user of the repo.
3. **In progress:** pull requests sent back or waiting on checks, issues that wait on their reporter, stacks that wait on the owner. Per repo, the count of `unsorted` issues: they carry labels but none of the pipeline's, so triage takes one only after someone adds `needs-triage`.
4. **Filed:** issues from proposals and audits, one line each.
5. **Left for the next wake:** what this wake did not get to, with the limit or the rule that held it back.

A wake with nothing to do writes one line saying so.

**The vault.** When the vault at `$VAULT_DIR` (default `~/vault`) has a `maintainer` type in its `schema.yaml`, the report also goes there. Read "Maintainer notes" in the vault's `CLAUDE.md` and, for each charter, write its note in that shape, creating the note on the charter's first wake: section 1 becomes `Needs you`, each observed repo gets a `Repos` line, and every merge, send-back, escalation, filed issue and audit of this wake gets a `Log` line. Sync as the vault's `CLAUDE.md` says, then follow the `dashboard` skill to refresh the dashboard.

**Done when** every repo that was not quiet has a line in the report or sits under "Left for the next wake", every merge in the changelog reads as merged by **Merge state** in this turn, no run of this wake is still working, and a vault that takes maintainer notes holds this wake's lines.
