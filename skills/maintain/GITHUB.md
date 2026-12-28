# GitHub

`<repo>` is `owner/repo`.

**Open pull requests:**

    gh pr list -R <repo> --state open --json number,title,isDraft,labels,headRepositoryOwner,author

**One pull request:**

    gh pr view <n> -R <repo> --json title,body,isDraft,labels,files,additions,deletions,baseRefName,headRefOid,headRepositoryOwner,mergeable,statusCheckRollup,closingIssuesReferences,comments

- The head commit is `headRefOid`. The branch is in a fork when `headRepositoryOwner` is not the repo's owner.
- The checks are `statusCheckRollup`.
- `mergeable` is `MERGEABLE` for a clean merge, `CONFLICTING` for a conflict, and `UNKNOWN` while GitHub has no answer.

**Merge**, without `--admin`:

    gh pr merge <n> -R <repo>

**Merge state.** Merged is `MERGED`:

    gh pr view <n> -R <repo> --json state

**Change the base:**

    gh pr edit <n> -R <repo> --base <default>

**Comment and label:**

    gh pr comment <n> -R <repo> --body-file <file>
    gh pr edit <n> -R <repo> --add-label <name> --remove-label <name>

**File an issue:**

    gh issue create -R <repo> --title '<title>' --label <name> --body-file <file>
