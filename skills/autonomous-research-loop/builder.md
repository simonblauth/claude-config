# Working with a builder

Read when someone else builds the subject's code and this loop measures it:
an agent pipeline that works a repo's issues, such as the `maintain` skill's
wakes, or a person. The builder lands code through its own review. The loop
is its **instrument**: it says whether what landed meets its bar, finds where
it does not, and proposes what to do about it.

STATE.md names the builder: the repo whose issues carry the hand-offs, and
the **measurement label** that marks a request to this loop.

Before the first launch, confirm from the user's rules that the session may
write to the builder's repo, and log it for the user at once when it may
not: a verdict that stays in STATE.md releases nothing.

A program that only answers requests has no best configuration and no stop
rule of its own. RECIPE.md holds the requests with their verdicts and
commits. While no request is measurable the loop launches nothing and the
check-ins go on.

## Who changes what

- The builder's branches and pull requests are the builder's. The loop
  commits to none of them and merges nothing.
- The loop's own changes, the trial fixes and knobs of its diagnosis units,
  live on a research branch it created or as patches in the research folder.
  They reach the default branch only through an issue the builder works.
- The bar is the user's. The loop measures against it and never moves it.

## Requests: from the builder to the loop

A **request** is an open issue with the measurement label. It asks whether
something that was built meets a bar, for example "the parser's output
matches the reference's on the conformance cases within the tolerance". The
builder's plan lets later issues depend on it, so the build waits for the
verdict.

- A request is measurable once every issue its **Depends on** line names is
  closed. Each measurable request is a candidate unit; the review still
  picks the order.
- Register it like any unit, against the default branch's commit. A request
  whose bar cannot fail gets a registration that can: post it on the issue
  as a comment and proceed.
- **SUPPORTED:** comment with the verdict table (numbers, comparator,
  commit, noise band) and close the issue as completed. This is what
  releases the issues that depend on it, so close on nothing less: an
  INCONCLUSIVE or marginal result leaves it open.
- **REFUTED or INCONCLUSIVE:** comment with the same table and the verdict
  as the registration's clauses give it, say that the issues depending on
  the request keep waiting, leave it open, and go to Findings. A headline
  that passes beside a guard that fails is not SUPPORTED.
- **A verdict holds for its commit.** When the default branch later changes
  files the measured path reads, re-run the request's cheapest guard, and
  reopen the issue with the numbers when it fails.

## Findings: from the loop to the builder

When a bar is missed, the loop finds out why before it hands anything over.

1. **Localize** with diagnosis units, one change each: the smallest case
   that still fails, then the component, by swapping one part for the
   reference's or comparing an intermediate quantity both sides produce.
2. **Try the fix** on the research branch, as SKILL.md's Code changes says:
   a tunable behind a knob, a defect as a tested fix without one.
3. **Stop at the streak cap** of Explore and exploit. A cause not found by
   then is handed over as what is known.
4. **File one issue per mechanism**, as new work for the builder's
   pipeline: for `maintain` that is the label `needs-triage`. The user's
   rules on labels decide where they say otherwise. It holds:
   - the registered clause that failed, with the numbers, the comparator and
     the commit
   - where the cause sits, and the evidence that puts it there
   - the change that met the bar on the research branch, as a commit or a
     patch, or the options still open with what each is expected to gain
   - the request that will judge the fix
5. Link the issue on the request, and add a Hand-offs line to STATE.md: the
   issue, and the unit that re-runs when it closes.
6. When the issue closes with a merged change, re-run the request's unit at
   the new commit under a new registration.

## When the target is not reached

A kill criterion met, or a budget spent with the bar still missed, is the
owner's decision and not the builder's. File one issue, filed like a
finding, whose title and first line say it is a decision for the owner, so
the builder's triage hands it on: the verdict, what bounded it, and the
ways forward (another approach, a bar the evidence could support,
stopping), each with its cost and your recommendation. The request stays
open. Units that do not depend on the answer go on.

## Check-in

1. List the open requests, and the state of every issue under Hand-offs.
2. A closed hand-off: its re-run is the next candidate.
3. A new measurable request: a candidate for the next review.
4. The default branch moved under a closed request: its guard is a
   candidate.

## Remote writes

An invocation of `/autonomous-research-loop` whose task names a builder
covers these writes in the builder's repo, where the user's rules let the
session write there: verdict and registration comments on requests, closing
and reopening requests, filing the issues of Findings and When the target is
not reached, and pushing the research branch. Each starts with your
attribution line as the global instructions define it. Nothing else is
covered. Where the rules allow no write, put the hand-off into STATE.md
under "Decisions logged for the user" and go on with what can be measured.

## Common mistakes

| Mistake | Fix |
|---|---|
| Closing a request on a marginal result | Close on SUPPORTED only; it releases the build |
| Handing over "it does not match" | Localize first: case, component, evidence |
| Fixing the builder's branch directly | Research branch, then an issue |
| Relaxing the bar to pass | The bar is the user's; file the decision |
| A finding filed and forgotten | Hand-offs line with the unit that re-runs |
