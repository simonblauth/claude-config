---
name: review-loop
description: >
  Review a merge or pull request, or just the current branch, with a fresh
  subagent per round: work each finding as a claim, carry declines forward,
  and stop on a clean round or the third. Grants one summary note on that
  request, and nothing else. Runs only on /review-loop.
argument-hint: "[MR/PR number, or nothing for the current branch] [--reviewer subagent|claude|codex]"
disable-model-invocation: true
---

# Review loop

A reviewer that reads the code before it reads your defense of the code. Each round is a fresh subagent, and the loop ends when a round comes back empty or the budget runs out.

## The grant

An explicit user invocation of `review-loop` (`/review-loop` or `$review-loop`) authorizes exactly one remote write: the step-6 summary note on the named request. Not approving, not merging, not a label. Reached from `issue-to-pr`, that skill's grant already covers the note and the loop's pushes.

Pushing the fixes depends on the target. A run invoked with a request number pushes each round's commits to the request's head branch in step 4 when the global "Owned remotes" rules allow that push. Those rules go by the repository the push lands on, and for a request from a fork that is the fork. Otherwise, including every run with no argument, a standalone run leaves its fixes as **local commits**: pushing them is a fresh ask, and until it happens the note says the fixes are local and absent from the request's diff. A note that credits commits a human cannot find is worse than no note.

## 1. Resolve the target

Run `git fetch origin` first, then resolve the base as a remote-tracking ref:

| Invoked | Target | Base | HEAD must sit on |
|---|---|---|---|
| With a number | that MR or PR | `origin/` + `target_branch` (`glab mr view <n> -F json`) or `baseRefName` (`gh pr view <n> --json baseRefName`) | `source_branch` or `headRefName`, from the same call |
| With no argument | the current branch | `git symbolic-ref --short refs/remotes/origin/HEAD`, already `origin/`-prefixed | wherever it is |
| From `issue-to-pr` | the request step 7 opened | the base that run already resolved | the branch step 7 pushed |

The change also has a **boundary**, the statement of what it set out to do. From `issue-to-pr` it is the one that run's step 1 recorded; with a number, the request's title and description; with no argument, the commit messages in `git log <base>..HEAD`. It fills the reviewer's boundary block in step 2, and step 3 measures each finding against it.

Both forges return a **bare** branch name, so `origin/` is yours to add. Diffing against a bare `main` in a checkout whose local `main` trails the remote pulls every upstream commit merged since into the review, and the reviewer then files findings against code this change never touched.

Read the **head** ref from that same call and confirm HEAD is on it before diffing. A number names a request on the remote; it says nothing about where this checkout is standing. HEAD left on `main` gives an empty diff, and the loop declares a live request clean; HEAD on some unrelated branch reviews that branch and then posts a step-6 note crediting findings about code the request never touched.

With a number, resolve the forge the way step 0 of the installed `issue-to-pr` skill does. With no argument nothing remote is read or written, so skip the forge entirely and skip step 6.

**Done when** the base is named as `origin/<branch>`, HEAD is confirmed on the head ref, and `git diff <base>...HEAD` prints a non-empty diff. An empty diff on a confirmed head means there is nothing to review; say so and stop. An empty diff with HEAD elsewhere is the wrong checkout, not a clean request.

## 2. Round loop, budget 3

`--reviewer` picks who reviews. Without it, the reviewer is the default the global instructions name for this machine, and `subagent` when they name none or name `copilot`, which this loop does not run. `subagent` follows [runtime guidance](references/runtime.md). `claude` or `codex` puts another model family on the review and follows [cross-model dispatch](references/cross-model.md); naming the runtime you are running in means `subagent`.

Each round starts **one fresh** reviewer, passing [reviewer.md](reviewer.md) verbatim with its placeholders filled. Resolve that file to an absolute path from this skill's installed directory, not the target repository.

Fresh per round, never a continued agent: a reviewer carried forward defends its earlier findings instead of re-reading the code. Every round reviews the **whole** diff against the base, never the increment, because a fix in round 1 can break what round 1 passed. Pass the target repository path and applicable instruction-file paths, and require the reviewer to read them.

If the runtime cannot provide an independent reviewer, report that the review loop is unavailable. A parent self-review is not a clean independent round.

## 3. Work each finding as a claim

**Every finding is a claim, not an order.** Sort it by what it asks for, then check it against the code.

- A claim that a line the diff wrote is **wrong**, in its result, its test coverage or a the applicable project instructions (`CLAUDE.md` or `AGENTS.md`) rule it breaks, is in scope whatever the boundary says. The boundary decides what the branch adds, and says nothing about how well it is written. Check it against the code, below.
- A claim that asks for **behavior the boundary does not name**, a case handled, a feature grown, a path covered, is out of scope, however real. It gets a decline that quotes the boundary, and a line in the step-5 hand-back proposing the issue it belongs in.
- A claim that **does not hold** gets a written decline naming what you checked and what you found, and no code change.
- A claim that **holds** is a symptom. Load `systematic-debugging` and trace it to the mechanism before touching code; the reviewer's Mechanism line is its hypothesis, and you confirm or replace it. Then grep for every site that mechanism runs, in the diff and outside it. Then `tdd`: one red test covering the class, one fix at the mechanism, one commit that also covers the sites the reviewer did not anchor.

Two findings with one mechanism are one fix and one commit. `tdd`'s minimal green is minimal for the class the test names, not for the reviewer's one line: a patch at the anchor that leaves the mechanism in place hands the next round a fresh anchor, and the loop turns into one commit per site.

Nothing is left in a third state. A finding you have not checked is not worked.

**Done when** every finding of the round has a commit or a decline, and no two commits remove the same mechanism.

## 4. Carry the round forward

When the grant above allows it, push the round's commits to the head branch with a plain `git push` as soon as the round is worked, before the next round or step 5. Never force: the head branch may carry someone else's commits.

Round N+1's prompt fills the reviewer's earlier-rounds block with both halves of round N: each fix with its mechanism and commit, and each decline with your reason. The reviewer then either drops a declined point or comes back with new evidence, and files a failure at a fixed mechanism as a missed site rather than a new bug. Without the declines the loop can never go quiet, because a fresh agent re-raises what the last one raised. Without the fixes it cannot tell you that a fix was a patch.

A finding filed against a fixed mechanism is that signal. Round N fixed a symptom. Go back to the mechanism, and when the same one comes back a second time, stop fixing sites and take the structure to the user.

## 5. Stop and report

The loop ends on a **clean round** (a reviewer that returns no findings) or on the **budget** (three rounds run). These are different outcomes, and the hand-back names which one happened, along with each round's reviewer. Three rounds still finding things is a result, not a success: say what the open findings are. List the out-of-scope findings separately, each with the issue it belongs in.

## 6. Summary note

One note on the request, under your attribution line as the global instructions define it. It records the rounds run, each round's reviewer (its model and effort, or the other runtime and the model that ran), how the loop stopped, each finding fixed with its commit, each finding declined with its reason, and whether those commits are pushed or still local. The forge's command comes from the file step 1 resolved.

One note, not one thread per finding. An agent opening threads against its own request and then replying to itself is theater, and the note is what a human reads. On a plain branch with no request, skip this step and put the summary in the hand-back alone.

## Rationalizations

| Excuse | Reality |
|--------|---------|
| "Round 2 only needs to see round 1's fixes" | Every round reviews the whole diff. A round-1 fix can break what round 1 passed. |
| "The reviewer said line 42, so fix line 42" | The anchor is a symptom. Fix the mechanism and every site it runs, in one commit. |
| "Minimal green means touch nothing but the anchor" | Minimal for the class the test names. A patch that leaves the mechanism in place buys the next round a fresh anchor. |
| "Round 2 found a new bug" (same mechanism as a round-1 fix) | Round 1 fixed a symptom. Back to the mechanism, and after a second miss, to the user. |
| "Keep the same reviewer, it has the context" | That context is the problem. Fresh agent per round. |
| "The reviewer found it, so it is in scope" | The reviewer read the diff, not the boundary. A real finding outside the boundary gets a decline and a proposed issue. |
| "The reviewer is wrong, moving on" | A decline is written down, with what you checked. Silence is not a decline. |
| "Three rounds ran, so it is clean" | Budget exhaustion and a clean round are different hand-backs. |
| "Skip loading project instructions" | Instruction compliance is part of the review. |
| "The default is right for every round" | Choose each round's reviewer from the `review` row by the diff: a large, risky or subtle diff takes a stronger choice, a small mechanical one a smaller one. Name the choice in the hand-back. |
| "One thread per finding is more traceable" | One note. Threads against your own request are theater. |
| "The base is `main`, that is what the API said" | Both forges return a bare name. Fetch, then diff against `origin/main`. |
| "The fixes are committed, so the note can claim them" | Unless the owned-remote rules allow pushing the request's head branch, standalone commits are local until a fresh ask pushes them. The note says which. |
| "The number names the request, so the diff is right" | The number is remote, HEAD is local. Confirm HEAD is on the head ref. |
