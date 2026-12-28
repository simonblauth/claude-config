# Charter format

`MAINTAINING.md` is eight sections in this order, under these headings, in 80 lines or fewer. A charter that covers several repos may take 150. A section with nothing to say holds the word `none`. Outside `Direction`, every entry is one line that a maintainer agent can check against a pull request: a path, a command, a kind of change, or a decision.

The charter covers pull requests. A rule about work that never becomes one, such as a commit the owner makes directly, stays where the repo already keeps it.

The charter says "maintainer agent" for the agent session that reads it and "owner" for the person who decides for the repo, and never a bare "maintainer".

The charter answers one question per section. Text that answers a different question, such as how to run a merge or how to word a comment, belongs to the maintainer agent's skill and is left out.

```markdown
# Maintaining <repo>

## Scope
Owner: <the person the maintainer agent escalates to, as a forge login>
Requesters: <whose issues count as requests: `owner`, `contributors`,
`anyone with access`, or logins separated by commas>
Releases: <`per change`: each pull request carries its own version bump.
`batched`: one release pull request per repo, which the owner merges>
- <owner/repo, one line per repo this charter covers>
<For repos that release together: the order their pull requests merge in.>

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
| Scope | know which repos and pull requests are its own, whose issues it works as requests, and the merge order across coupled repos | the owner's words, the repos' release setup |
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
- **A charter may cover several repos.** `Scope` lists each as `- owner/repo`, with no patterns: the list is the on-switch. A name without a host is on the forge the charter is on. A repo elsewhere starts with its host, such as `gitlab.com/acme/tools/parser` or `github.com/acme/parser`. A GitLab repo's name includes its subgroups. When the top group's own name has a dot, write the host in front, since a first part with a dot is read as a host. An entry in any other section holds for every listed repo unless it starts with one repo's name, as in `- owner/repo: shadow` under `Autonomy`. A repo's own `MAINTAINING.md` replaces the shared charter for that repo. A charter with no list covers the repo it lives in; one with a list covers its own repo only when the list names it.
- **A login belongs to one forge.** In `Owner` and in a list of logins under `Requesters`, a login without a host counts only on the forge the charter is on. For a repo on another forge, add the person's login there after a comma, with its host: `Owner: ada, gitlab.com/ada-lab`. Where `Owner` names no login for a forge in `Scope`, nobody counts as the owner there.
- **`Requesters` separates requests from reports.** An issue from a requester is something the owner's side asked for. An issue from anyone else is a report: it gets worked only as a fix to behaviour the repo already promises. Without the line, only the owner is a requester. `contributors` adds everyone with access and everyone with a merged commit.
- **`Releases` says who ships.** Without the line, releases are `per change`: a pull request bumps the version where the repo's rules ask for it. With `batched`, a maintainer agent's pull requests leave the version alone. A wake asks for one release pull request once a repo's ready work is merged, and a release pull request always escalates. Use it where a merged version bump publishes, and the owner wants to release a run of changes at once.
- **`Not covered` is required.** A repo whose checks cover everything it promises is rare. Name at least the guarantees marked `checked by: nothing`.
