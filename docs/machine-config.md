# Machine config

Settings that differ between machines live in `~/.config/claude-config/config.toml`
(`$XDG_CONFIG_HOME/claude-config/config.toml` when that is set), outside the repo.
A source can be a private repo, and naming it here would publish it. With no file,
nothing changes.

```toml
targets = ["claude", "codex"]   # the default for --target

[review]
default = "subagent"            # copilot, subagent, claude or codex

[vars]
share_scratch = "/data/claude"  # fills {{share_scratch}} in rule files

[vault]
inputs = ["calendar", "github"]  # outside inputs the vault brief and wrap read

[hooks]
usage_limit_continue = true     # opt-in Claude hooks, off by default

[maintain]
charters = ["<owner>/<repo>"]   # repos whose MAINTAINING.md the scheduled maintainer agent works from
window = ["19:00", "05:00"]     # optional: wakes start new work only between these local times

[models.claude]
min_effort = "medium"             # no choice goes below this ...
max_effort = "xhigh"              # ... or above this, which also caps Claude's maxEffortLevel

[models.claude.limits]
haiku = { max_effort = "medium" } # per-model bounds inside those

[models.claude.tasks.review]
default = "sonnet@medium"
allowed = ["opus@high"]

[models.codex.tasks.review]
default = "default@medium"        # default: the model in Codex's own config

[[sources]]
repo = "git@github.com:<owner>/<my-rules>.git"
rules = "all"
skills = "all"

[[sources]]
repo = "git@github.com:<owner>/<colleague-config>.git"
ref = "main"                    # optional, defaults to the remote's default branch
skills = ["some-skill", "another-skill"]
```

- `targets` lists the runtimes that `install` and `check` cover without `--target`.
  When it is not set, that is `claude`. `check --hook` ignores the list and checks
  `claude` unless `--target` names another. `targets` goes above the first table, or
  TOML reads it as a key of that table.
- `review.default` adds a line to both runtimes' global instructions. `issue-to-pr`
  and `review-loop` take it as their reviewer when no `--reviewer` is given.
- A source is a repo with `rules/` and `skills/<name>/SKILL.md` folders. It
  installs only what `rules` and `skills` pick, each `"all"` or a list of names; a
  rule's name is its path under `rules/` without `.md`. A source that picks nothing
  or has neither folder is an error, and so is a name the source lacks or a file or skill that two places
  provide. `install` clones or fetches each source into `.cache/`. Source skills
  install as they are, without this repo's patches, except that Antigravity's
  `SKILL.md` frontmatter conversion applies to them too.
- `[vault] inputs` lists the outside inputs the vault `brief` and `wrap` read on
  this machine, and the forges `report` reads. The vault template's `vault-rules.md`
  names the inputs they know. `github` and `gitlab` read every repo of yours;
  `github:<owner>` and `gitlab:<group>` read only the repos under that owner or group.
- `[maintain]` configures the scheduled wakes of the `maintain` skill. `charters` is
  required: each entry is `owner/repo` on GitHub or `host/group/repo` on GitLab, such
  as `gitlab.com/acme/tools/parser`. The other keys and their defaults: `workspace` (`~/workspaces/maintain`, the
  only directory a wake runs in), `max_runs` (4 implementer runs per wake),
  `max_runs_per_repo` (2), `max_audits` (1), `window` (none: any time),
  `respect_quota` (`true`: a wake starts nothing new once the session's usage status
  is past `allowed`), `improve_lines` (1500 changed lines) and `improve_days` (14)
  before the next `improve` audit of a repo, `architecture_lines` (5000) and
  `architecture_days` (60) for an architecture review, `architecture_first` (`false`:
  a repo's first architecture review waits for that churn; `true` makes one full
  review due for every repo that has had none), and `audit_backlog` (3 open
  audit issues hold further audits back).
- `[hooks]` turns on Claude hooks that most machines don't need. Each
  installs into `settings.json` only when set to `true`. The one hook so far is
  `usage_limit_continue`, described under [Install and check](../README.md#install-and-check).
- `[models]` sets, per runtime and per task kind (`explore`, `audit`, `implement`,
  `review`, `design`, `judgment`), the model and effort a subagent starts on
  (`default`) and the other choices an agent picks from, stronger or smaller,
  by how complex, consequential or open-ended the work is (`allowed`). Each is `model@effort`; Claude takes the aliases `opus`, `sonnet`,
  `haiku` and `fable`. A task's `models` list restricts its choices; the built-in
  `design` and `judgment` take only `opus`, and keep that when the config changes
  their default. Built-in defaults fill every task kind and bound the config
  leaves out, and a choice outside its bounds is an error.
- Install renders the result as a Models section in both runtimes' instructions:
  the prose and task kinds come from `instructions/models.md`, and `cc.py` fills
  in the table, the bounds and the cross-model line,
  with the other runtime's `review` entry for `review-loop --reviewer
  claude|codex`. A subagent that fits no kind inherits its parent's model and
  effort. On Claude, `max_effort` becomes `maxEffortLevel` in `settings.json`,
  which caps every request including the main session's, and
  `hooks/model_guard.py` refuses an `Agent` call whose model or effort is outside
  the table. `CLAUDE_CODE_EFFORT_LEVEL` in the environment overrides every
  Claude effort.
- `{{name}}` in a Markdown rule becomes the `[vars]` value of that name, or `none`
  when it is not set.
- Claude Code gets the rules in `~/.claude/rules/`. Codex has no path-scoped rules,
  so each rule is appended to `AGENTS.md` with its frontmatter shown as written,
  and a line saying it applies only to files matching the `paths` globs there.
- `check` reads the cached clones, so `--local-only` stays offline. Without it,
  `check` also reports a source with commits the cache lacks.

Claude settings that differ on one machine go into `claude-settings.json` beside
`config.toml`. Install applies it to the repo's `settings.json` as a
[JSON Merge Patch](https://www.rfc-editor.org/rfc/rfc7386): an object merges key
by key, `null` removes a key, and any other value, a list too, replaces the repo's.
It is JSON, not TOML, because removing a key takes a `null`. The keys Claude Code
owns (`model`, `effortLevel`, `modelSettings`) stay as installed, and the
`[models]` effort cap still sets `maxEffortLevel`.

```json
{
  "theme": "light",
  "env": { "MY_VAR": "1" },
  "attribution": null
}
```
