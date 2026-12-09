# Charter format

`MAINTAINING.md` is eight sections in this order, under these headings, in 80 lines or fewer. A section with nothing to say holds the word `none`. Outside `Direction`, every entry is one line that a maintainer agent can check against a pull request: a path, a command, a kind of change, or a decision.

The charter covers pull requests. A rule about work that never becomes one, such as a commit the owner makes directly, stays where the repo already keeps it.

The charter says "maintainer agent" for the agent session that reads it and "owner" for the person who decides for the repo, and never a bare "maintainer".

The charter answers one question per section. Text that answers a different question, such as how to run a merge or how to word a comment, belongs to the maintainer agent's skill and is left out.

```markdown
# Maintaining <repo>

## Scope
Owner: <the person the maintainer agent escalates to, as a forge login>
<The repos this charter covers. For repos that release together: each one,
and the order their pull requests merge in.>

## Direction
<Two to four sentences: what the project is for and who relies on it.>
Non-goals:
- <What the project will not become, one per line, or "none".>

## Guarantees
- <A promise the code makes to its users> (checked by: <test, CI job, or "nothing">)

## What green means
- <A command or CI job that must pass on the head commit> (run by: <CI | the maintainer agent>)
Not covered:
- <What can break while every command above passes>

## Standing decisions
- <A decision the owner already made that settles a recurring question.>
ADRs: <the directory, or "none">

## Critical paths
- <A path, a glob, or a named part of a file such as a function or a settings key.
  A pull request that touches it always escalates.>

## Autonomy
<`merge`: the maintainer agent merges on its own judgment.
`shadow`: it records each verdict and the owner merges.>

## Open
- <A decision only the owner can make> (until then: <interim rule>)
```

## What each section is for

| Section | The maintainer agent uses it to | Source |
|---|---|---|
| Scope | know which pull requests are its own, and the merge order across coupled repos | the repos' release setup |
| Direction | reject a change that grows the project where the owner does not want it | the owner's words |
| Guarantees | spot a change that weakens a promise, and know which promises no test defends | the owner's words, tests |
| What green means | know how far a passing run can be trusted, and where to read instead | CI config, test commands you ran |
| Standing decisions | settle a question without asking again | the owner's words, ADRs |
| Critical paths | escalate on sight | the owner's words |
| Autonomy | know whether its merge verdict merges or only reports | the owner's words |
| Open | act safely where the owner has not decided | your draft |

## Rules of the format

- **ADRs are standing decisions.** Name their directory once. The maintainer agent reads them there, so the charter does not restate them.
- **Every maintainer agent escalates a change to the charter, an ADR, a CI workflow or an agent instruction file.** An agent instruction file is one a runtime loads to work on this repo, such as `AGENTS.md`, `CLAUDE.md` or a file under `.claude/`. Instructions the repo ships as its product, such as a skill it distributes, are ordinary content. `Critical paths` lists what this repo adds.
- **A command nothing runs automatically is still green's definition.** Mark it `run by: the maintainer agent`. A test that is skipped where the charter was written goes under `Not covered`.
- **The charter sets ground rules, not a list of what may merge.** Outside `Critical paths`, the maintainer agent judges each pull request against the other sections. A new charter starts with `Autonomy` at `shadow`, and only the owner changes it to `merge`.
- **`Not covered` is required.** A repo whose checks cover everything it promises is rare. Name at least the guarantees marked `checked by: nothing`.
