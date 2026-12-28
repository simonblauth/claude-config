# GitHub

Resolved by step 0 of [`../SKILL.md`](../SKILL.md). `<repo>` is `owner/repo`.

## Reading repos

**Visibility.** Private means `PRIVATE`:

    gh repo view <repo> --json visibility

**One repo:**

    gh repo view <repo> --json nameWithOwner,visibility,defaultBranchRef,pushedAt

**All repos.** The last activity is `pushedAt`. A result of exactly 1000 repos means the list is truncated: stop and say so.

    gh repo list <owner> --no-archived --source --limit 1000 --json nameWithOwner,visibility,defaultBranchRef,pushedAt

## Selecting issues

**Triage candidates.** The second query repeats with `label:needs-triage`:

    gh issue list -R <repo> --label needs-info --limit 200 --json number,comments
    gh issue list -R <repo> --search 'no:label' --limit 1

**Ready issues:**

    gh issue list -R <repo> --label ready-for-agent --search 'no:assignee -label:agent:claimed' --limit 200 --json number,title,createdAt,closedByPullRequestsReferences

**One issue:**

    gh issue view <n> -R <repo> --json number,title,state,labels,assignees,createdAt,closedByPullRequestsReferences

**Work in flight.** `closedByPullRequestsReferences` of the two commands above names an open pull request.

**Dependency state.** One lookup answers for issues and pull requests alike:

    gh api repos/<repo>/issues/<n> --jq '{state, state_reason, merged_at: .pull_request.merged_at}'

Landed is a closed issue with `state_reason` `completed`, or a pull request with `merged_at` set. `not_planned` and `duplicate` did not land.

**Claim age:**

    gh api repos/<repo>/issues/<n>/timeline --paginate --jq '.[] | select(.event == "labeled" and .label.name == "agent:claimed") | .created_at'

## Writing

**Labels.** Compare names ignoring case, as GitHub does. Create without `--force`:

    gh label list -R <repo> --limit 200 --json name
    gh label create <name> -R <repo> --color <color> --description "<description>"

**Change labels:**

    gh issue edit <n> -R <repo> --add-label <name> --remove-label <name>

**Comment:**

    gh issue comment <n> -R <repo> --body-file <file>
