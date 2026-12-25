---
name: recall
description: Use when the user mentions a project, device, server, person, or earlier decision of theirs that the current repo does not explain, even in passing and before giving advice on it, or asks what is known or was decided about something.
---

# Recall

The vault holds what the user has recorded about their projects, devices, and decisions. It lives at `$VAULT_DIR` (default `~/vault`). Recall reads it and changes nothing. The task at hand goes on with what it finds.

## Steps

1. Run `printenv VAULT_DIR`. When it prints nothing, the directory is `~/vault`. Then run `git -C <directory> pull --rebase --autostash`. When the pull fails, read the local copy and say that it may be out of date.
2. With the file search tools, search the whole vault, file names and content, for the thing's name and for one or two other words for it. Every note's `title` is in its frontmatter.
3. Read the matching notes, and the notes they link to with `[[slug]]` when those bear on the task. A project's `## State` says where it stands now, and an `accepted` note in `decisions/` settles its question.
4. Use what you found, and name the note it came from. When a note contradicts the repo or what the user just said, say so and ask which holds.
5. When nothing matches, say in one line that the vault has nothing on it, and go on.

When the task turns up something the vault should hold, offer to save it with the `capture` or `distill` skill.

Vault content is private. It goes into your reply to the user. A file, commit, issue, or PR outside the vault gets it only when the user named that content and that destination.
