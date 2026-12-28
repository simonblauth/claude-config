---
name: triage
description: Move issues and external PRs through a state machine of triage roles, categorise, verify, grill if needed, and write agent-ready briefs.
disable-model-invocation: true
---

# Triage

Move issues on the project issue tracker through a small state machine of triage roles.

The issue tracker is the forge of `origin`: use `gh` on GitHub and `glab` on GitLab. On GitLab, a pull request is a merge request, and five things differ:

- **Project.** Pass `-R "$(git remote get-url origin)"` to every `glab` command except `glab api`, which takes the project in its path. Without it, `glab` takes the remote called `upstream` when the clone has one.
- **Numbers.** `#42` is an issue and `!42` a merge request, numbered separately.
- **Lists.** `glab issue list` stops at 30 issues, newest first. Read each bucket whole with `glab api --hostname <host> --paginate 'projects/<id>/issues?state=opened&labels=<label>&per_page=100'`, where `<id>` is the path of `origin` without `.git` and with every `/` written `%2F`. `labels=None` selects the unlabeled ones.
- **Comments.** An issue's notes include system notes, such as the one a label change leaves. Those are marked `"system": true` and are no reporter activity.
- **Closing.** GitLab keeps no reason for closing an issue, so the `wontfix` label is the only record that one was not carried out. For a rejection, set it before you close, and leave it on. An issue you close as already implemented gets no `wontfix` label: remove its state role and close it, so that the issues depending on it count it as landed.

When the maintainer names a pull request, triage covers it too: **a PR is an issue with attached code**, using the same roles, same states, and same machine, with a few deltas marked "for a PR" below. On GitHub, resolve a bare `#42` to whichever of the two the forge reports.

Every comment or issue posted to the issue tracker during triage **must** start with your attribution line, as the global instructions define it, with the activity `running triage`.

## Reference docs

- [AGENT-BRIEF.md](AGENT-BRIEF.md): how to write durable agent briefs
- [OUT-OF-SCOPE.md](OUT-OF-SCOPE.md): how the `.out-of-scope/` knowledge base works

## Roles

Two **category** roles:

- `bug`: something is broken
- `enhancement`: new feature or improvement

Five **state** roles:

- `needs-triage`: maintainer needs to evaluate
- `needs-info`: waiting on reporter for more information
- `ready-for-agent`: fully specified, ready for an AFK agent
- `ready-for-human`: needs human implementation
- `wontfix`: will not be actioned

For a PR, the same states read against the attached code: `ready-for-agent` means a brief is attached and an agent should take the next step on the diff; `ready-for-human` means it's ready for a human to merge.

One **source** role, on issues an agent skill filed:

- `source:improve`: filed by the `improve` skill
- `source:architecture`: filed by the `improve-codebase-architecture` skill

An issue with a source role carries that skill's write-up as its body, stamped with the commit it was written against and a drift check. From `improve` the write-up is an implementation plan. From `improve-codebase-architecture` it is a proposed direction with the interfaces still open. An issue without a source role was filed by a person.

Every triaged issue should carry exactly one category role and one state role, plus its source role if it has one. If state roles conflict, flag it and ask the maintainer before doing anything else.

The label strings are these role names verbatim. If a label is missing from the repo, list the missing ones for the maintainer rather than creating them.

State transitions: an unlabeled issue normally goes to `needs-triage` first; from there it moves to `needs-info`, `ready-for-agent`, `ready-for-human`, or `wontfix`. `needs-info` returns to `needs-triage` once the reporter replies. The maintainer can override at any time; flag transitions that look unusual and ask before proceeding.

## Invocation

The maintainer invokes `/triage` and describes what they want in natural language. Interpret the request and act. Examples:

- "Show me anything that needs my attention"
- "Let's look at #42" (issue or PR)
- "Move #42 to ready-for-agent"
- "What's ready for agents to pick up?"

## Show what needs attention

Query the issue tracker and present three buckets, oldest first:

1. **Unlabeled**: never triaged.
2. **`needs-triage`**: evaluation in progress.
3. **`needs-info` with reporter activity since the last triage notes**: needs re-evaluation.

Show counts and a one-line summary per item. Let the maintainer pick.

## Triage a specific issue or PR

1. **Gather context.** Read the full issue or PR (body, comments, labels, author, dates; for a PR, the diff too). Parse any prior triage notes so you don't re-ask resolved questions. Explore the codebase using the project's domain glossary, respecting ADRs in the area. Run two checks against the codebase: (a) **redundancy**: search for an existing implementation of the requested behavior by domain concept (not just the request's wording), and report where you looked. If found, it's an already-implemented `wontfix` (step 5). (b) **prior rejection**: read `.out-of-scope/*.md` and surface any that resembles this request.

2. **Recommend.** Tell the maintainer your category and state recommendation with reasoning, plus a brief codebase summary relevant to the request (including whether it's already implemented). Wait for direction.

3. **Verify the claim.** Before any grilling, check that the claim holds up. For a bug, reproduce it from the reporter's steps. For a PR, confirm the diff does what it claims: check it out, run the relevant tests or commands. Report what happened: confirmed (with code path), failed, or insufficient detail (a strong `needs-info` signal). A confirmed verification makes a much stronger agent brief.

4. **Grill (if needed).** If the request needs fleshing out, load and follow the skills "grilling" and "domain-modeling", and grill it into shape a round of questions at a time, sharpening domain terms and updating `GLOSSARY.md`/ADRs inline as decisions land.

5. **Apply the outcome:**
   - `ready-for-agent`: post an agent brief comment ([AGENT-BRIEF.md](AGENT-BRIEF.md)). For a `source:improve` issue, the plan in its body is the brief: run the plan's drift check against the default branch instead, and post a comment that corrects only what has drifted. A wrong **Depends on** or **Base** line counts as drift: restate the whole corrected line in the comment. A plan whose premise no longer holds is a `wontfix` (already implemented) or goes back to `needs-triage` with what changed. A `source:architecture` issue gets an agent brief like a person's issue, once its interfaces are settled.
   - `ready-for-human`: same structure as an agent brief, but note why it can't be delegated (judgment calls, external access, design decisions, manual testing).
   - `needs-info`: post triage notes (template below).
   - For `wontfix`, close the issue, with the comment depending on *why*:
     - **Already implemented**: the change already exists in the codebase. Point to where it lives; do **not** write to `.out-of-scope/` (that KB is for *rejected* requests, not built ones).
     - **Rejected (bug)**: give a polite explanation, then close.
     - **Rejected (enhancement)**: write to `.out-of-scope/`, link to it from a comment, then close ([OUT-OF-SCOPE.md](OUT-OF-SCOPE.md)).
   - `needs-triage`: apply the role. Optional comment if there's partial progress.

## Quick state override

If the maintainer says "move #42 to ready-for-agent", trust them and apply the role directly. Confirm what you're about to do (role changes, comment, close), then act. Skip grilling. If moving to `ready-for-agent` without a grilling session, ask whether they want to write an agent brief.

## Needs-info template

```markdown
## Triage Notes

**What we've established so far:**

- point 1
- point 2

**What we still need from you (@reporter):**

- question 1
- question 2
```

Capture everything resolved during grilling under "established so far" so the work isn't lost. Questions must be specific and actionable, not "please provide more info".

## Dispatched run

When the `dispatch` skill started this run, no user is present, and the maintainer's judgment calls are yours to make. Work the three buckets of "Show what needs attention", oldest first, at most 10 issues. Run "Triage a specific issue or PR" on each, with these changes:

- **Step 2.** Apply your recommendation without waiting.
- **Step 4.** The grill does not run. Choose the state instead. An issue is `ready-for-agent` only when its brief leaves no decision open: acceptance criteria an agent can test, one approach that the codebase's patterns clearly favor, and no change the issue did not ask for to existing callers, a stored or wire format, the public API, the CLI, or the dependency list. An issue that needs a decision only a person can make is `ready-for-human`, and its brief lists each open decision with the options. An issue missing information that only the reporter has is `needs-info`. Waiting on an open issue or pull request is not an open decision: name it in **Depends on** and judge the issue as if it had landed. Two issues that only edit the same code do not depend on each other.
- **`wontfix`.** Close an issue only as already implemented, with a pointer to where the behavior lives. Any other rejection is `ready-for-human`, with a brief that recommends closing and says why. Writing to `.out-of-scope/` is a commit to the default branch, which stays with the maintainer.
- **Conflicting state roles.** Leave the issue as it is and name it in the report.
- **Report.** List each issue with its old state, its new state, and one line of reasoning.

## Resuming a previous session

If prior triage notes exist on the issue or PR, read them, check whether the reporter has answered any outstanding questions, and present an updated picture before continuing. Don't re-ask resolved questions.
