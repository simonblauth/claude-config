---
name: autonomous-research-loop
description: Autonomous research loop, one reviewed unit of runs at a time, on the local node or a remote runner, for training recipes, implementation performance and other research with measurable runs. Runs only on /autonomous-research-loop.
argument-hint: "[environment rules file] [task] | check-in <research folder>"
disable-model-invocation: true
---

# Autonomous research loop

## Overview

One live unit at a time, one change per run, every verdict measured against
the noise band and the cost. You pick the next unit from the
finished ones after an independent review. The loop runs on its own.

**Core principle:** never predetermine the queue. Each launch is the single
most informative unit given everything finished so far, and every claim is a
number with its comparator until someone has tried to break it.

This file is the loop every program shares. What a run is, how it is
replicated and what it may change come from a subject file (Subjects).
STATE.md records which files a program reads:

| File | Read when |
|---|---|
| training.md | the runs train a model |
| performance.md | the runs time an implementation against a reference implementation |
| agreement.md | the runs compare an implementation's output with a reference's, such as a port |
| feasibility.md | the goal is a go or no-go decision on an idea, not its best configuration |
| long-runs.md | a run on the local node takes longer than 10 minutes, the Bash tool's longest timeout |
| remote-runs.md | the environment rules name a remote runner: runs are submitted and execute elsewhere |
| builder.md | someone else builds the subject's code and this loop measures it |
| templates.md | writing a prompt, STATE.md, a registration or a report |

## Arguments

- `check-in <research folder>`: a scheduled check-in; go to Check-in.
- Otherwise an argument that names an existing file is the environment rules
  file (Environment rules), and any other text is the task. Go to Before the
  first launch.

## Definitions

- **Unit:** what the loop pre-registers, launches and reviews as one step.
  With long runs (long-runs.md) a unit is one run. With short runs it is a
  batch inside one lever class, run in sequence: a sweep of one knob, or one
  variant with its replicates.
- **Reference:** the run a change is compared against, named in its
  pre-registration (usually the current best; the baseline for a new lever).
- **Replicate:** a repeat of one configuration that redraws every noise source
  the subject names, with the evaluation pinned.
- **Noise band:** the per-metric spread between two replicates, |B / A - 1|,
  read with the subject's judged statistic at the judged point. One pair is a
  provisional band (a single draw); two or more pairs make a width. Until it
  is measured, every difference inside the subject's default band is
  unreadable.
- **Lever class:** a family of changes that act through one mechanism. The
  subject lists its classes.
- **VOID:** a run whose result cannot be read (did not reach the judged point,
  another evaluation or sample set, cost over its cap, a crash, or one of the
  subject's VOID signatures). A VOID run neither supports nor refutes.
- **INCONCLUSIVE:** a readable run that meets neither its SUPPORTED nor its
  REFUTED clauses; its registration names the follow-up.
- **Design leak:** what the loop learns about the held-out set by choosing runs
  on it.
- **Mode:** a run's label: explore, exploit, calibration or diagnosis
  (Explore and exploit).
- **Judged point and window:** the point the registration reads (the run's
  last evaluation unless stated), and the last ten evaluations before it for
  smoothed values and slopes.
- **Calibration run:** a replicate: of the reference while it has fewer than
  two, otherwise of the current best.
- **Reference validity:** a reference produced with older code or another
  evaluation is re-run before it anchors a comparison.

## Subjects

A subject file fills these slots. Copy the values the program uses into
DEFINITIONS.md.

- **Run and progress unit:** what one run is, and what counts its progress.
- **Replicate:** which noise sources a replicate redraws and what stays
  pinned.
- **Default band and judged statistic:** the band assumed until one is
  measured, and what a clause reads.
- **Lever classes and safe levers:** the classes, and the levers allowed
  before the user confirms what is feasible in deployment.
- **Pipeline brief:** what the brief in Before the first launch covers.
- **VOID and crash signatures:** results that cannot be read, and the log
  lines that mean a crash.
- **Registration additions:** what every registration of this subject states.
- **Diagnostics:** what to read after a unit, in order.

A program may combine subjects. When no subject file fits, define the slots
in DEFINITIONS.md, have the design review check them, and log that for the
user.

## Environment rules

The site's rules (storage, cost, where runs execute, paths, project rules)
live in an **environment rules file**, never in this skill: the path
given as the argument, else `RESEARCH_RULES.md` in the working directory.
Its skeleton in templates.md names the required sections.

- **No file, or a required section missing or empty: stop.** Name the missing
  file or section, show the skeleton's headings, and launch nothing, create
  no research folder. At a check-in the same finding stops launching; log it
  in STATE.md.
- A file written before the Runs section existed has a `Node busy` section
  in its place: read that as Runs on the local node.
- Restate the file's rules at the start and record its path in STATE.md.
- Every subagent prompt starts with the subagent rules block from
  templates.md, which carries the file verbatim.

The loop's own rules, on top of the file:

- On the local node, one job at a time, busy as the file defines it. The job
  owns its RAM (`free -g` before anything else runs). Anything it reads
  (package, entry point, configs, input data) is frozen until it exits. On a
  remote runner, remote-runs.md holds instead.
- Reviewers are fresh general-purpose agents, never forks, on the `judgment`
  task of your Models section: a fork inherits your reading.

## Autonomy

The loop is fully autonomous and never waits for the user. It stops only when
the user says so, on the stop rule (Explore and exploit), or on a budget
(Budgets).

- Restate the task and the plan, then proceed without waiting for a go.
- A question that only the user can answer is logged in STATE.md under
  "Decisions logged for the user" with the default you took, and never blocks
  a launch. A proposal to change the user's objective is logged the same way
  and not adopted.
- A rule the user adds mid-run goes into STATE.md verbatim at once, and into
  the next pre-registration; check-ins and the subagent rules block read it
  from there.
- While the user is away, reports go to STATE.md and HISTORY.md.

## Budgets

A program may carry a deadline, a cost limit, both or neither. They come from
the task or the environment rules file, never from the loop. Record them in
STATE.md.

- **Deadline:** the time the user wants the result by. Launch no unit whose
  expected end, from the reference's timing and with its read-out and
  review, lies past it.
- **Cost limit:** a program has one when the environment rules file names
  a ledger, and only then. Every rule of this skill about the ledger,
  reservations, entries and settling holds under a cost limit and for no
  other program: without one, paid runs launch with no reservation. The
  limit lives in the ledger, which its owner created; the rules file names
  its path, the price, and what stops a run that overruns. Every `ledger` command below is
  `uv run --script <this skill's directory>/scripts/ledger.py`.
  1. Before a paid launch, run `ledger reserve <path> <amount> --label <run>`
     with the most the run can cost: the price times everything it can use
     before it is stopped. A run that nothing stops has no such amount:
     do not launch it. Reserve every run of a unit before launching any of
     them; when one is refused, settle the others at 0.
  2. Write the printed entry id into STATE.md beside the run, then launch.
  3. When the run has ended, however it ended, run `ledger settle <path>
     <id> <cost>` with its cost, read or computed as the rules say. A launch
     that never started settles at 0. An entry settles once: settle a run
     only while `ledger status` lists its entry as open.
- **Exit 1 from `reserve` is the cost limit:** the run it refused is not
  launched.
- **The ledger belongs to its owner.** The loop never creates one, edits
  one, or moves to another, and the ledger's limit holds where the task
  names a different one. A task that names a cost limit while the rules
  file names no ledger is a cost limit without its ledger: treat it as a
  missing file. While the ledger's file is missing, a ledger
  command fails any other way, or STATE.md names a paid run the ledger does
  not, launch nothing paid, log it for the user with the command that would
  repair it, and check again at every check-in. The check-ins stay: this
  is a wait for the owner's repair, not a spent budget.

**When a unit does not fit a budget,** a smaller one takes its place only
through a registration of its own that can still be read at that size: a
run stopped before its judged point, or fewer replicates than the band
needs, cannot. Work that costs nothing and bears on the objective goes on:
the pipeline brief, the instrument check, the design review, the analyses in
the gaps. When neither is left, let a live run finish and file it, write
the report into STATE.md and HISTORY.md (the run report of templates.md for
the best so far, or VERDICT.md), remove the check-ins and stop. A budget
that ends a feasibility program gives feasibility.md's "not shown within
budget".

## Before the first launch

1. **Restate** goal metric and its strata, the budgets, fixed decisions and
   the hard constraints (from the environment rules file, not memory). If the
   user named no metric, take the one the project docs use on real data and
   log it. Name the goal (optimize, or feasibility.md), the subject files,
   where runs execute (the local node, with long-runs.md when the reference
   takes longer than 10 minutes, timed once if unknown; or remote-runs.md)
   and the builder if there is one (builder.md); record them in STATE.md. Ask which levers are
   feasible in deployment. Until answered, run only the subject's safe
   levers; the others wait, logged.
2. **Set up the research folder** (Documentation) with STATE.md from the
   skeleton. If earlier work on the topic exists, extend its folder instead
   of starting a second one.
3. **Tooling:** reuse the repo's launcher if it has one and it refuses to start
   when the node is busy (else wrap it); otherwise write one that refuses a
   busy node (on a remote runner with a cost limit: a paid submission
   without its ledger entry),
   runs one config, tees a per-run log, and has a dry-run mode whose
   exit code is not hidden behind a pipe; every launch passes a dry run first.
   Add a compare script (metric at matched progress, per stratum) and the
   runs.csv generator.
4. **Pipeline brief** from a read-only `explore` subagent: the subject's brief, what the
   evaluation scores on which sample set, and where every series is logged.
5. **Check the instrument.** The evaluation logs every quantity the objective
   is judged on, per stratum. Define each statistic once, in code. Test every
   read-out statistic on an ideal case and a null case before it may promote
   or demote a run.
6. **Design review** by a fresh reviewer: verify the premise from existing
   data, judge the mechanism, rank levers with their reachability.
7. **First unit:** if the reference has fewer than two replicates with the
   evaluation pinned, the first unit calibrates it; otherwise the design
   review's top lever.
8. **Check-ins:** create them (Unattended operation) before the first launch.

## Unattended operation

- **Check-ins every hour,** prompt `/autonomous-research-loop check-in
  <research folder>`. Create them with the first of these the session has:
  1. a scheduled task that fires into this session, which outlives a restart
     of the session;
  2. the session cron tool (`CronCreate`, recurring, `7 * * * *`), whose
     jobs end with the session;
  3. the `loop` skill in self-paced mode.

  A scheduled task that starts a fresh agent elsewhere cannot reach this
  machine and does not count. Read the chosen tool's description for when
  its jobs expire and how late they fire, and write into STATE.md which one
  runs and when it has to be recreated. A check-in fires only while the
  session is idle, so with short runs it restarts a loop that stopped.
- **One review at a time:** before ending a turn with a reviewer in flight,
  write "review in progress: <agent>, started <time>" into STATE.md. A
  check-in that finds that line waits for the report instead of starting a
  second review; clear the line when the report is filed. A line older than
  60 minutes, or one whose agent no longer exists (a restart kills it), is
  stale: clear it and start a fresh reviewer.
- **When no unit can be read against the noise,** the next unit calibrates
  the reference; it is not another variant.

### When a run has crashed or hangs

On a remote runner, remote-runs.md replaces steps 1 and 2.

1. Classify first, from the log tail, `dmesg`, `df`, `nvidia-smi` and the
   process list: out of memory (the device, or the host OOM killer ending
   this run because of its own memory), one of the subject's crash
   signatures, a code error, killed from outside (a reboot, or `dmesg`
   showing another process's memory caused the kill), an environment fault
   (disk full, a GPU error, `nvidia-smi` failing), or a hang (process alive,
   log silent for more than three progress intervals, device utilization
   flat).
2. A hang or a dead run is the loop's own run, not someone else's job: stop it
   (SIGINT, then SIGTERM) and kill leftover child processes whose command
   line is this run's entry point and config, so the device frees. Never
   touch a process the loop did not launch.
3. Killed from outside with the configuration unchanged: resume from the last
   checkpoint once, or re-run once if the run has no checkpoints. Out of
   memory, a crash signature or a code error: do not retry unchanged. A code
   error goes through the systematic-debugging skill and is fixed with a
   test; the fixed run is a new run under a new name with its own
   registration.
4. File the crashed run VOID in HISTORY.md and STATE.md with the log lines
   that show the cause. If no fix is ready, launch the calibration run on
   the local node; a remote runner is left idle unless a band needs the
   run (remote-runs.md).
5. An environment fault, or a second crash in a row, stops launching: log it
   in STATE.md for the user, leave the node idle, and re-check at every
   check-in; resume the loop once the fault is gone. This is the one idle the
   loop allows, and it is not waiting for a decision.

### Check-in

1. Read `<research folder>/STATE.md`, then the environment rules file and
   every file of this skill that its Program section names: the subjects,
   and remote-runs.md, long-runs.md, feasibility.md and builder.md where
   they apply. Its rules, holds and next actions override this
   list.
2. Check the job directly: on the local node the process list,
   `nvidia-smi` and the log's last line; on a remote runner the state
   command of the environment rules.
3. Crashed or hanging: When a run has crashed or hangs.
4. A review in progress and not stale: wait for its report.
5. A unit ended: under a cost limit, settle every ended paid run whose
   entry is still open (Budgets), then The loop, from filing its numbers to the launch.
6. With a builder: builder.md's check-in.
7. The next unit does not fit a budget: Budgets.
8. Reply with two lines of status.

## The loop

```
unit ends -> file its numbers (HISTORY entry, TRIED row, runs.csv, STATE)
          -> fresh reviewer analyses it and recommends the next unit
          -> you choose, pre-register, and file the choice with its reason
          -> implement and test the change (Code changes)
          -> diff the resolved config and the code against the reference;
             dry run
          -> launch, then report
```

- **Review gate.** The next unit is chosen only after the review; while a unit
  runs you prepare candidates and pick none. Use the reviewer prompt from
  templates.md; save the prompt and the report in reviews/ as soon as the
  report arrives.
- **Every reviewer finding gets an outcome** before the next launch: adopted,
  or declined into TRIED.md with the condition that would reopen it.
- **Let runs finish.** Stop early only on collapse or when the user says so.

### Code changes

- Implement each change test-first (tdd skill). With long runs, edit in the
  worktree (long-runs.md); with short runs, edit the main tree while nothing
  runs.
- **A change whose old behaviour stays a candidate sits behind a config knob
  whose default reproduces the reference**, so a refuted change stays inert
  for every later run. A change for which a knob is impossible is reverted
  after a REFUTED or VOID verdict.
- **A defect fix takes no knob:** the old behaviour fails a test of what the
  subject itself promises, so nothing would ever select it. It is still the
  unit's one change, registered and measured. Its test decides whether it
  stays; the verdict says how much of the gap it explains. A fix that stays
  is committed, and the fixed code is the reference from then on.
- Before a
  calibration or reference run, check `git diff` that no unreferenced change
  is active.
- A config diff does not show a code change: check `git diff` for the code
  too.

## Pre-registration

Before launch, the unit's entry in HISTORY.md follows the header in
templates.md: hypothesis, lever class and mode with the mechanism, the one
changed knob, the reference, the clauses, and the subject's registration
additions.

- SUPPORTED, REFUTED and VOID clauses, each able to fail given what is already
  known. Check VOID first. Write one-sided clauses one-sided; check that
  conjunctions can be met together.
- **Every registration has a per-stratum guard:** the headline metric on the
  smallest or hardest stratum and a shape or structure metric, against the
  reference. An aggregate-only registration passed a run that was worse where
  it mattered.
- A clause decided inside the noise, or inside the disagreement of two
  estimators, is marginal, never robust. A narrow miss is a miss.
- The cost clause is relative: benchmark the change against the reference
  and cap at that plus a margin.

## Explore and exploit

- **Label every run** explore (the first run of a lever class), exploit (a
  refinement inside one), calibration (a replicate) or diagnosis, with the
  reason.
- **Every run needs a mechanism.** "Untried" is not a case for an explore run;
  exploit needs a measured slope of the metric against the knob, or a named
  missing combination.
- **Keep the lever-class table in TRIED.md current:** untried, explored,
  exploited, closed, with evidence and runs; declined levers carry their
  reopen condition.
- **Cap the streak.** After three or four exploit runs in one class without a
  new mechanism, the next run explores, or the reviewer justifies staying.
- **Close a class by its fitted response law:** fit on all qualifying runs,
  compare the remaining gain with the noise in the same units, record the law
  and its residual.
- **Check reachability by the kind of change,** not by mode: any run that
  changes what the system outputs or transforms the data first gets a cheap
  check, off the device, that it can move the target at all.
- **Stop rule:** stop the search when no class has a reachable gain above the
  noise, or each further run mainly adds design leak; spend the local node
  on calibration or on extending the winner instead, and submit nothing
  more to a remote runner. A feasibility program stops
  on feasibility.md's rule.
- **A lever outside the fixed decisions** is logged for the user as soon as
  the evidence names it (it may be the largest gain).

## Measurement

- **Both ends are noisy.** Replicate the reference as well as the variant
  before a comparison enters the result; one reference replicate can be the
  lucky one, and a drifting reference compared at one point is a moving
  target.
- **Replicate nulls:** one difference is a single draw, not a width. Use fresh
  draws for each pair, measure at the operating point, run to the full budget
  on every judged series. A result that breaks a band cannot recalibrate it.
- **Evaluation randomness** (sampled inputs, masks, crops) is seeded
  independently of the run's own seed, or replicates change the test too.
- **Criteria wider than jitter:** judge on the subject's judged statistic,
  not on one raw value.
- **Matched progress, not only matched step count:** a change that slows
  progress looks converged at a point where the reference had not turned yet
  either; compare it where it reaches the reference's state.
- **A rising aggregate can be a trade:** decompose by stratum before calling it
  a turn; one stratum can improve while another loses.
- **A control must run past the effect's onset.**
- **Weighting hides strata:** check how the headline weights subgroups; keep
  outputs the input already reveals out of the headline.
- **Every number names its comparator, checkpoint, point, definition and
  sample set.** Check any superlative against the whole table.
- **When a read-out is added,** re-rank every finished run on it and backfill
  the reference.
- **Endpoints, not the best of N evaluations along a run:** the best of N
  noisy passes is biased upward. A selection the subject validates (such as
  training.md's selection group) is allowed.

## Analyses in the gaps

Run them off the device, while a unit runs or between units.

- **Distribution gap:** compare what the system was built or tuned on with
  what it is judged on, on the axis the errors concentrate on; error on cases
  absent from the first is a data ceiling.
- **Target-noise ceiling:** score two independent realizations of the
  ground truth against each other with the production metric (a second
  simulation seed, a repeat measurement). Smooth versus raw is not a ceiling.
- **A proxy analysis shows what information exists, not what to build.** Audit
  where every feature comes from and whether the deployed system can compute
  it without the target. Simulate through the real code path, compare at
  equal row counts, report the spread over replicates and proxies. Prefer robust
  estimators over linear fits.
- **Per-sample side files** (weights, labels) get a structure test and a
  fingerprint.
- **Count the design leak:** report where a chosen value sits against the
  held-out statistic; a growing leak is a reason to stop.
- **A deliberately leaky diagnosis run** is allowed when labelled so; build the
  legal variants from it.

## Documentation

Everything the program produces goes into one folder in the repo, named for
the module and topic (`<module>_<topic>_research/`): notes, configs,
scripts, reviews, derived data, patches. Nothing a document cites may live
only in a session's temporary directory. When an existing folder is renamed
into it, leave a symlink under the old name.

| File | Holds | Changes |
|---|---|---|
| STATE.md | objective, program files, running unit, rules and holds, check-ins, logged decisions, next actions, folder map; under about 100 lines | rewritten after every step; read first at every check-in and after compaction |
| RECIPE.md | current best: config, numbers against the reference with the noise band, open points (VERDICT.md instead in a feasibility program) | rewritten when the best changes |
| FINDINGS.md | findings that outlive any run, each with evidence and strength | rewritten when a finding changes |
| TRIED.md | lever classes, one row per run (class, mode, change, corrected verdict, key numbers), declined levers, errata | a row per run or review |
| DEFINITIONS.md | every term, statistic, index and subject slot, with the code that computes it | when a term is added |
| HISTORY.md | pre-registrations, interims, results, review summaries, decisions, user rules | append only; a correction is a new entry plus a pointer on the wrong one |
| runs.csv | one row per run, measured facts, from a script | regenerated, never typed |
| reviews/ | every subagent prompt and report, reviewer scripts | a file per report, saved on arrival |
| tools/, data/, patches/ | read-out scripts; derived CSVs and noise bands; code not yet in the main tree | as needed |

- After every unit or review: append HISTORY, add the TRIED rows, regenerate
  runs.csv, rewrite STATE; rewrite RECIPE and FINDINGS when they change.
- Numbers first; an interpretation is a hypothesis until a review has tried to
  break it. A correction reaches the entry, the TRIED row, STATE, RECIPE and
  FINDINGS.
- File a review in HISTORY as a summary (ten lines, a disagreement table, the
  corrections); the full report lives in reviews/.
- If the loop reads the held-out set to choose runs, state the bias where
  numbers are reported.
- Analysis scripts keep their work under `main()`, and log realized values
  after any quantization.

## Common mistakes

| Mistake | Fix |
|---|---|
| Starting without the environment rules file | Stop; the file comes first |
| Waiting for the user's go | Proceed; log the question in STATE.md |
| Queueing units up front, or picking before the review | One at a time, after the review |
| Calling a gain from one replicate of either end | Replicate both; two-replicate means |
| Registration without a stratum guard | Guard the smallest stratum and the shape |
| Judging a slower change at the same step count | Compare at matched progress |
| Many exploit runs in one class | Cap the streak; explore needs a mechanism too |
| Trusting a read-out statistic untested | Ideal and null case first |
| Proxy fit used as a design | Audit feature sources; label it an information check |
| Correction only in prose | The TRIED row, STATE, RECIPE, FINDINGS too |
| A cited file left in the session's temp dir | Copy it into the research folder |
| Check-ins lost with the session | Prefer a scheduled task; recreate session crons at every session start |
| A paid run launched before its reservation | Reserve, write the id into STATE.md, then launch |
| A run cut down to fit what the ledger has left | Exit 1 is the limit; a cheaper unit needs its own registration and must stay readable |
| A knob that keeps a bug selectable | A defect fix is a tested change without a knob |
| A second reviewer started by a check-in | "Review in progress" line in STATE.md |
| Retrying a crash unchanged | Classify first; a fix is a new run |
| Absolute cost cap | Relative, from a benchmark |
| Adopting a slower variant for a small gain | A RECIPE open point, not the base |
