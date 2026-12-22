# Remote runs

Read when the environment rules file's Runs section names a remote runner: a
cluster, a queue or a cloud service that runs what the loop submits. This
file replaces the local node's rules of SKILL.md; long-runs.md is not read.
Every command for the runner comes from the environment rules file: this file
names none.

## What changes

- **A run is a submission.** Give each one a name no earlier submission had.
  Its id goes into STATE.md in the turn that submits it, beside its commit
  and, under a cost limit, its ledger entry: a submission STATE.md does not name is lost at the
  next compaction and still costs.
- **A run executes a commit, not the working tree.** The registration names
  the commit. The tree is free to edit while the run is live. Getting the
  commit to the runner follows the environment rules and the user's rules on
  pushing; where they do not allow it, log that for the user and launch
  nothing remote.
- **Units stay one at a time; a unit's runs may be live together.** The
  replicates of one configuration, or the points of one sweep, are submitted
  together up to the limit the rules give. The next unit is still chosen
  after the review.
- **An idle runner costs nothing, so nothing is launched to keep it busy.**
  A calibration run is submitted because a band needs it.
- **Dry run on this machine first:** the entry point's dry-run mode at the
  run's commit, before the submission. The first submission to a runner is
  the smallest case that exercises the whole path, with a reservation of its
  own.
- **Outputs go where the rules' Storage section puts them.** Fetch what the
  read-out needs into the research folder as the rules say; cite larger
  results at their path.

## Order of a submission

1. Dry run passes.
2. Under a cost limit (SKILL.md, Budgets): `ledger reserve` succeeds for
   every run of the unit, and the entry ids are in STATE.md.
3. Submit, and write the run's id into STATE.md.
4. A submission the runner refused settles at 0.

Wherever this file names a reservation, an entry or settling, it means a
program under a cost limit; without one those words drop out and the rest
of the rule holds.

## State

Read a run's state only with the rules' state command. No answer from the
runner is not a state, and says nothing about the run: it may still be
executing and costing. While the runner is silent, submit and resubmit
nothing, log the silence in STATE.md after the second check-in without an
answer, and go on once the state command answers again.

## When a run has failed or is stuck

This replaces steps 1 and 2 of SKILL.md's crash handling; steps 3 to 5 hold.

1. Classify from the runner's state and the run's own log:
   - **failed in the run:** a code error, out of memory, or one of the
     subject's crash signatures
   - **runner fault:** the state command reports the run ended through a
     lost node, a preemption, a failed start, or the code or the data not
     reaching the node
   - **stopped at its limit:** the overrun stop of the rules ended it
   - **stuck:** running for more than twice the reference's time with its
     log silent for more than three progress intervals, or queued for
     longer than the queue limit the rules give. Time in the queue is not
     run time: without such a limit a queued run is waiting, not stuck.
2. Cancel a stuck run with the rules' cancel command. Cancel only runs whose
   id STATE.md names. A run that was stuck in the queue is a runner fault in
   step 4; one that was stuck while running is a hang of the run and is not
   resubmitted unchanged.
3. Settle the ledger entry of every ended run with what it cost, crashed and
   cancelled ones included, each once (SKILL.md, Budgets).
4. A runner fault is "killed from outside" in step 3 of SKILL.md: resubmit
   that run once, at once, under a new name and a new reservation, while
   the unit's other runs go on. When the reservation is refused, wait for
   those runs to settle and try once more. A run that its limit stopped
   before the judged point is VOID, and the reference's time in STATE.md is
   corrected from it; a longer limit needs a new registration.

## Common mistakes

| Mistake | Fix |
|---|---|
| Submitting, then recording at the end of the turn | Reserve, record, submit, record |
| Reserving the expected cost | Reserve the most the run can cost before it is stopped |
| A cancelled run left open in the ledger | Settle it with what it used |
| Reusing a submission name | A new name each time |
| Reading "no output yet" as still running | The state command decides |
| Resubmitting while the runner does not answer | Silence is no state; the first run may still be live |
| Filling an idle runner with variants | Nothing is launched to keep it busy |
