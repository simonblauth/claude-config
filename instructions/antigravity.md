## Antigravity

Project instructions live in `AGENTS.md` or `GEMINI.md` at the project or directory root.

The owned-remotes file is `$ANTIGRAVITY_CONFIG_DIR/plugins/claude-config/owned-remotes.md`
(default `~/.gemini/config/plugins/claude-config/owned-remotes.md`). Read it before any
write on a remote.

Load named skills from the session's skill catalog and follow their `SKILL.md`.
Resolve supporting files relative to that installed skill directory, not the
working repository. Use `ask_question` when multiple-choice clarification helps,
otherwise ask in plain text. Never assume a Claude tool name or Claude/Codex model
identifier applies here.

When delegating with `invoke_subagent`, pick `Model` (`flash_lite`, `flash`,
`pro`, or `inherit`) by task weight: use `flash_lite` or `flash` for narrow
`explore` lookups, and `inherit` or `pro` for `audit`, `implement`, `review`,
`design`, and `judgment`. Antigravity takes no separate effort setting.
