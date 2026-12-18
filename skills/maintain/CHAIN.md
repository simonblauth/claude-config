# A body of work

The user named work to see through: a tracking issue, a list of issues, or a label. The run ends when that work is merged, or when every step still open waits on the user.

## 1. Order the chain

Read every named issue, and for a tracking issue every issue it lists. Read each one's **Depends on** line as the "Dependencies" paragraph of the installed `dispatch` skill describes. The chain is those issues in dependency order.

An issue that is not `ready-for-agent` is not ready to run:

- unlabelled or `needs-triage`: start a dispatched `triage` run for the repo, then read the label again
- `ready-for-human` or `needs-info`: it waits on the user. Collect these for one question round.

## 2. Run what is ready

Read `SKILL.md` in the installed `dispatch` skill directory and follow it for `issue-to-pr`, with an issue-list scope of every chain issue whose dependencies have landed. Dispatch's rules hold, with two changes: you do not stop at its summary, and its proposals come to step 3 instead of being listed for the user.

As each run reports a pull request, decide it by [GATE.md](GATE.md). A merge can make the next issues ready: start them without waiting for the rest.

**Batched releases.** Where the charter says `Releases: batched`, only a release pull request changes the version. Add to dispatch's preamble that the pull request carries no version bump, whatever the repo's own instructions say about one. This replaces dispatch's rule that a repo's last target carries the bump: tell no target to carry it. The gate sends back a pull request that bumps it anyway. An issue that asks for the release itself is the one exception: its preamble asks for the bump, and the gate escalates its pull request.

**Stacking.** An escalated pull request does not hold the issues that depend on it. Most escalations end with the owner reading one thing and merging, such as a small change on a critical path. Run the dependent issues stacked: name the escalated pull request's head branch to dispatch as the issue's stack base, so the new pull request targets that branch. Two kinds take no stack: a pull request you sent back, and an escalated one where your recommendation to the owner is to decline it or to rework it substantially.

A stack is worked from the bottom. When the owner merges the lower pull request, set the next one's base to the default branch with `gh pr edit <n> --base <default>`. Send it back for a rebase onto the default branch when it no longer merges cleanly, or when its file list still shows the lower pull request's changes, as it does after a squash merge. Otherwise decide it again from step 1 of the gate. When the owner changes or closes the lower one, tell the implementer of each pull request above it what changed.

## 3. Weigh the proposals

Each run's report lists proposals: problems found outside its issue. Implementers are diligent to a fault. Most proposals are nits, and "the next step needs this" is the implementer's claim, not a fact.

1. **Judge each one.** Check it against the default branch, then decide whether it is worth doing at all: it fixes something that will hurt, or a step of the chain cannot be done well without it. Drop the rest, with one line each in the report.
2. **Group what you keep.** Proposals from different runs about the same thing, and small ones in the same area, become one issue.
3. **Place each issue.** File it under your attribution line, labelled `needs-triage`.
   - The chain needs it: give it a **Depends on** line that places it, triage it as in step 1, and add it to the chain.
   - It is useful on its own: leave it filed. It is not part of this chain.

The chain may grow by the small additions its issues turn out to need. It does not grow in scope: an addition that brings a feature or a goal the named work did not have is feature creep. File that outside the chain, or ask the user when you think the work needs it.

## 4. Loop

Repeat steps 2 and 3. A question to the user holds only the issues that depend on its answer: the rest of the chain keeps moving. Ask with the question tool, several questions in one round, each with your recommendation.

**Done when** every chain issue is closed by a merged pull request, or waits on an answer you have asked for. The step-4 report of `SKILL.md` then adds: the chain in the order it ran, the issues you filed and which proposals each one groups, and the proposals you dropped.
