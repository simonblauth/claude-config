# The gate

One pull request in, one verdict out: **merge**, **send back**, or **escalate**. The review loop already read the diff. The gate reads the written record and decides whether this repo wants the change.

## 1. Is it the gate's

Read it fresh, with **One pull request** of the repo's forge file. That file also says how the forge shows a fork, the checks and whether a pull request merges cleanly.

The gate decides a pull request when all of these hold. Otherwise leave it untouched and name it in the report.

- Its head branch lives in the repo itself, not in a fork.
- Its body starts with an attribution line, as the global instructions define it.
- It is not a draft and carries no `hold` label. Either one is the owner's stop sign.

Steps 2 to 6 run in order, and the first one that yields a verdict ends the gate: go to step 7.

## 2. Entry conditions

| Condition | When it fails |
|---|---|
| A review ran: the pull request has the review summary note, or the run's report has a `REVIEW` line other than `not run` | send back, asking the implementer to run its review step |
| Every check on the head commit finished and passed | wait while one runs; send back when one failed |
| Where the charter says `Releases: batched`: the pull request leaves the repo's version alone, unless its issue asks for the release | send back, asking the implementer to take the version bump out |
| It merges cleanly | read it again after a minute while the forge has no answer yet; send back on a conflict |

## 3. Escalate on sight

Compare the file list with the charter. Escalate without opening code when the pull request touches:

- an entry of `Critical paths`. Where the entry names part of a file, read that file's hunk headers to see whether the part is touched.
- the charter, an ADR, a CI workflow, or an agent instruction file the repo's runtimes load
- anything an `Open` entry's interim rule sends to the owner
- the repo's version, where the charter says `Releases: batched`: this is a release pull request

The body, the review note and the file list you already hold ground the question you put to the owner.

## 4. Run what green needs

Run every `What green means` entry marked `run by: the maintainer agent` on the head commit, in a scratch clone with every config, cache and output root pointed at scratch. A failure sends back.

## 5. Read the record

Read the pull request body, the review summary note, the issue with its acceptance criteria, and the file list with its line counts. With no linked issue, the body's statement of the change is what the change is measured against. Then open code only for these reasons, and only the hunks they point at:

- **Two written claims disagree:** the body against the issue, the body against the file list, the review note against the body, the run's report against the review note, the body against what the code or the docs it describes say today.
- **An open finding:** the review stopped on its budget or declined a finding, and you have to judge what is left.
- **Green cannot vouch:** the change sits in something the charter lists under `Not covered` or marks `checked by: nothing`. Read the hunks that change what the code or text does. In a large change of this kind, sample the rest and say in the verdict what you read.

Hold what you read against the charter: `Direction` and its non-goals, each of the `Guarantees`, the `Standing decisions`, and the ADRs in the directory it names.

## 6. Verdict

This step is your judgment. The charter gives the ground rules; no list says what may merge. Decide as the owner would after a careful read, and weigh three things:

- **Blast radius.** How much of what already exists the change alters, and whether anyone asked for that. Adding something new is small: it is wrong only when it works against `Direction`, bloats what it joins, or repeats what the repo already has. Changing what exists is where the care goes: a renamed flag or option, a changed default or output, a changed stored format, or a side effect such as a fingerprint that changes and invalidates a cache. A change to existing behaviour that the issue asked for is wanted. One that arrives as a side effect, or that the issue did not name, is large however few lines it takes.
- **Fit.** Whether the change serves `Direction`, keeps every one of the `Guarantees`, and follows the `Standing decisions` and the ADRs. A change that makes a product decision its issue did not make does not fit, however well it is built.
- **Evidence.** How far the green run and the review vouch for this particular change. What the charter lists under `Not covered` rests on your own read in step 5.

Then:

- **Merge** when every change to existing behaviour is one the issue asked for, the change fits, the evidence covers it, and no doubt is left.
- **Send back** when the record or the code shows a defect, a missing piece the issue asked for, or an open review finding that matters. A review that stopped on its budget with only nits open is not a reason. Send back as well when the part the issue asked for stands and the pull request adds a part it did not ask for: ask the implementer to take the extra part out, and name that part in the report as a proposal.
- **Escalate** when the change alters existing behaviour in a way nobody asked for, when it goes against the charter or an ADR, when the decision is the owner's to make and cannot be split off as above, or when a doubt is left. Say what you would do.

Write the verdict with one line for each of the three. A pull request sent back twice escalates on the third failure.

## 7. Act

Every comment starts with your attribution line, with the activity `running maintain`, and leads with the verdict. Write `@name` only to notify the owner on an escalation.

- **Stacked.** A pull request whose base is not the default branch never merges, whatever the verdict. A merge verdict becomes a comment that says it is ready once the pull request below it lands.
- **Merge.** Read the head commit again; when it moved since step 1, go back to step 1. Then merge exactly as **Merge** says, with the merge method the repo's recent history uses. Never past a branch protection or a rule of the project: a refused merge escalates. Confirm it with **Merge state**, comment what you checked, and, where the repo has checks on its default branch, wait for them in the background. A red default branch after your merge stops every further merge in that repo and escalates.
- **Send back.** Comment: the verdict, the evidence the implementer can check, one ask, and that the fix arrives as new commits. When this session started the implementer, resume it with `SendMessage` and the same text. Otherwise the report names the pull request as waiting for a re-dispatch.
- **Escalate.** Comment the question: the decision, the options with their cost, your recommendation, and any disagreement in the record you have seen. Add the label `ready-for-human`. With the user present, first link each pull request to the thread when the runtime has a tool for that, even though you only reviewed it. Then ask them with the question tool, several escalations in one round, with each pull request's full URL in its question.
- **Shadow.** A merge verdict becomes a comment that says you would merge and why, plus the label `ready-for-human`. Send-backs and escalations act as above.
