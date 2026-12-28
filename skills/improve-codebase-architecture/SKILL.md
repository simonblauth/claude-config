---
name: improve-codebase-architecture
description: Scan a codebase for deepening opportunities, present them as a visual HTML report, then grill through whichever one you pick.
disable-model-invocation: true
---

# Improve Codebase Architecture

Surface architectural friction and propose **deepening opportunities**: refactors that turn shallow modules into deep ones. The aim is testability and AI-navigability.

This command is _informed_ by the project's domain model and built on a shared design vocabulary:

- Load and follow the skill "codebase-design" for the architecture vocabulary (**module**, **interface**, **depth**, **seam**, **adapter**, **leverage**, **locality**) and its principles (the deletion test, "the interface is the test surface", "one adapter = hypothetical seam, two = real"). Use these terms exactly in every suggestion, and don't drift into "component," "service," "API," or "boundary."
- The domain language in `GLOSSARY.md` gives names to good seams; ADRs in `docs/adr/` record decisions this command should not re-litigate.

## Process

### 1. Explore

**Scope before you scan: YAGNI.** Deepening a module pays off by making future changes to it easier, so put extra weight on the parts of the codebase that have recently changed. Decide *where* to look before you look:

- If the user named a direction (a module, a subsystem, a pain point), take it, and skip the inference below.
- Otherwise, walk back a good stretch of the commit history (`git log --oneline`) to find the codebase's hot spots, the files and areas that keep coming up, and let those paths pull your attention first. If the changes are scattered with no clear hot spot, widen the net.

Read the project's domain glossary (`GLOSSARY.md`) and any ADRs in the area you're touching first.

Then spawn a sub-agent with a fresh context window to walk the codebase, on a model and effort chosen from the `audit` row of the Models section of your instructions. Don't follow rigid heuristics; explore organically and note where you experience friction:

- Where does understanding one concept require bouncing between many small modules?
- Where are modules **shallow**, with an interface nearly as complex as the implementation?
- Where have pure functions been extracted just for testability, but the real bugs hide in how they're called (no **locality**)?
- Where do tightly-coupled modules leak across their seams?
- Which parts of the codebase are untested, or hard to test through their current interface?

Apply the **deletion test** to anything you suspect is shallow: would deleting it concentrate complexity, or just move it? A "yes, concentrates" is the signal you want.

### 2. Present candidates as an HTML report

Write a self-contained HTML file to the OS temp directory so nothing lands in the repo. Resolve the temp dir from `$TMPDIR`, falling back to `/tmp` (or `%TEMP%` on Windows), and write to `<tmpdir>/architecture-review-<timestamp>.html` so each run gets a fresh file. Open it for the user (`xdg-open <path>` on Linux, `open <path>` on macOS, `start <path>` on Windows) and tell them the absolute path.

The report uses **Tailwind via CDN** for layout and styling, and **Mermaid via CDN** for diagrams where a graph/flow/sequence reliably communicates the structure. Mix Mermaid with hand-crafted CSS/SVG visuals: use Mermaid when relationships are graph-shaped (call graphs, dependencies, sequences), and hand-built divs/SVG when you want something more editorial (mass diagrams, cross-sections, collapse animations). Each candidate gets a **before/after visualisation**. Be visual.

For each candidate, render a card with:

- **Files**: which files/modules are involved
- **Problem**: why the current architecture is causing friction
- **Solution**: plain English description of what would change
- **Benefits**: explained in terms of locality and leverage, and how tests would improve
- **Before / After diagram**: side-by-side, custom-drawn, illustrating the shallowness and the deepening
- **Recommendation strength**: one of `Strong`, `Worth exploring`, `Speculative`, rendered as a badge

End the report with a **Top recommendation** section: which candidate you'd tackle first and why.

**Use GLOSSARY.md vocabulary for the domain, and the `codebase-design` skill's vocabulary for the architecture.** If `GLOSSARY.md` defines "Order," talk about "the Order intake module," not "the FooBarHandler," and not "the Order service."

**ADR conflicts**: if a candidate contradicts an existing ADR, only surface it when the friction is real enough to warrant revisiting the ADR. Mark it clearly in the card (e.g. a warning callout: _"contradicts ADR-0007, but worth reopening because…"_). Don't list every theoretical refactor an ADR forbids.

See [HTML-REPORT.md](HTML-REPORT.md) for the full HTML scaffold, diagram patterns, and styling guidance.

Do NOT propose interfaces yet. After the file is written, ask the user: "Which of these would you like to explore?"

### 3. Grilling loop

Once the user picks a candidate, load and follow the skills "grilling" and "domain-modeling". Walk the decision tree with them: constraints, dependencies, the shape of the deepened module, what sits behind the seam, what tests survive.

Side effects happen inline as decisions crystallize:

- **Naming a deepened module after a concept not in `GLOSSARY.md`?** Add the term to `GLOSSARY.md`. Create the file lazily if it doesn't exist.
- **Sharpening a fuzzy term during the conversation?** Update `GLOSSARY.md` right there.
- **User rejects the candidate with a load-bearing reason?** Offer an ADR, framed as: _"Want me to record this as an ADR so future architecture reviews don't re-suggest it?"_ Only offer when the reason would actually be needed by a future explorer to avoid re-suggesting the same thing; skip ephemeral reasons ("not worth it right now") and self-evident ones.
- **Want to explore alternative interfaces for the deepened module?** Load and follow the skill "codebase-design" and use its design-it-twice parallel sub-agent pattern.

## Dispatched run

When the `dispatch` skill started this run, no user is present. Step 1 runs as written. Step 2 files issues instead of writing the report, and step 3 does not run: the grilling belongs to whoever picks the issue up.

The `gh` commands below are for GitHub. When `origin` is on GitLab, run these instead. `<url>` is `git remote get-url origin`, `<host>` is its host, and `<id>` is its path without `.git` and with every `/` written `%2F`. Without them, `glab` takes the remote called `upstream` when the clone has one:

- issues: `glab api --hostname <host> --paginate 'projects/<id>/issues?labels=source:architecture&state=all&per_page=100' --jq '.[] | {iid, title, state, labels, description}'`. GitLab keeps no reason for closing an issue: a closed one was rejected when it carries the `wontfix` label.
- open merge requests: `glab api --hostname <host> --paginate 'projects/<id>/merge_requests?state=opened&per_page=100' --jq '.[] | {iid, title, description}'`, and the files of one with `glab api --hostname <host> --paginate 'projects/<id>/merge_requests/<iid>/diffs?per_page=100' --jq '.[].new_path'`
- filing: `glab issue create -R <url> --title "<title>" --label source:architecture,needs-triage --description-file <file> --yes`

Use a `--paginate` listing only when the call exits 0: a rate limit can stop it after some pages.

1. Read every issue labelled `source:architecture`, open and closed: `gh issue list --label source:architecture --state all --limit 500 --json number,title,state,stateReason,body`. Drop a candidate that an open issue covers, or that a closed issue rejected (`stateReason` is `NOT_PLANNED`). Read the open pull requests too, with `gh pr list --state open --limit 200 --json number,title,body,files`, and drop a candidate that one already carries out, naming the pull request in the report.
2. Rank the remaining candidates the way the report's **Top recommendation** would. File the `Strong` candidates, at most 3, as issues with `gh issue create --label source:architecture --label needs-triage`.
3. Each issue body carries the report card as text: **Files**, **Problem**, **Solution**, **Benefits** and **Recommendation strength**, in the domain and design vocabulary above. Add `Planned at: commit <short SHA>, <date>` and a drift check that triage can run: `git diff --stat <SHA>..HEAD -- <files>`. Leave interfaces out, as step 2 does.
4. Report the candidates you did not file, with their strength.
