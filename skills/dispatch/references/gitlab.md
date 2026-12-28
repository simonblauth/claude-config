# GitLab

Resolved by step 0 of [`../SKILL.md`](../SKILL.md). Commands verified against `glab` 1.141.0 and the gitlab.com REST API, except the ones under "Writing", which are taken from `glab`'s help.

The commands below use three forms of a repo's full name, such as `gitlab.com/acme/tools/parser`:

- `<host>`: `gitlab.com`. Pass it on every `glab api` call: without it, the working directory decides which instance answers.
- `<id>`: the path without the host, with each `/` as `%2F`: `acme%2Ftools%2Fparser`
- `<url>`: `https://` and the full name, for `-R`

**Quote every path**, since `?`, `&` and `[` mean something to the shell. **Page every list** with `--paginate` and `per_page=100`: `glab issue list` and `glab label list` stop at 30 without a word. A `--paginate` call can print some pages and then fail, for example on a rate limit, so use its output only when it exits 0. That status is lost behind a pipe.

## Reading repos

**Visibility.** Private means `private`. `internal` is not private: every signed-in user of the instance reads it.

    glab api --hostname <host> 'projects/<id>' --jq .visibility

**One repo:**

    glab api --hostname <host> 'projects/<id>' --jq '{path_with_namespace, visibility, default_branch, last_activity_at, archived}'

**All repos.** A scope can name a project, a group or a user, and the path does not say which. Try **One repo** first. When it answers 404, the scope is a group:

    glab api --hostname <host> --paginate 'groups/<id>/projects?include_subgroups=true&with_shared=false&archived=false&per_page=100' --jq '.[] | select(.forked_from_project == null) | {path_with_namespace, visibility, default_branch, last_activity_at}'

A personal namespace is not a group, so that call answers 404 for one. Then use `users/<name>/projects?archived=false&per_page=100` with the same `--jq`. The last activity is `last_activity_at`.

## Selecting issues

**Triage candidates.** Unlabelled issues are `labels=None`. The query repeats with `labels=needs-triage`:

    glab api --hostname <host> 'projects/<id>/issues?state=opened&labels=None&per_page=1' --jq '.[].iid'
    glab api --hostname <host> --paginate 'projects/<id>/issues?state=opened&labels=needs-info&per_page=100' --jq '.[].iid'

For each `needs-info` issue, read its comments. System notes, such as the one a label change leaves, are no reply:

    glab api --hostname <host> --paginate 'projects/<id>/issues/<n>/notes?per_page=100' --jq '.[] | select(.system | not) | {created_at, author: .author.username, body}'

**Ready issues:**

    glab api --hostname <host> --paginate 'projects/<id>/issues?state=opened&labels=ready-for-agent&not[labels]=agent:claimed&assignee_id=None&per_page=100' --jq '.[] | {iid, title, created_at, description}'

**One issue:**

    glab api --hostname <host> 'projects/<id>/issues/<n>' --jq '{iid, title, state, labels, assignees: [.assignees[].username], created_at, description}'

**Work in flight.** An entry with `state` `opened` is an open merge request that closes the issue:

    glab api --hostname <host> --paginate 'projects/<id>/issues/<n>/closed_by?per_page=100' --jq '.[] | {iid, state}'

For the stop rule's test, whether an open merge request names the issue at all, read `issues/<n>/related_merge_requests` the same way.

**Dependency state.** Issues and merge requests have their own numbers and their own lookups:

    glab api --hostname <host> 'projects/<id>/issues/<n>' --jq '{state, labels, duplicate_of: ._links.closed_as_duplicate_of, moved_to_id}'
    glab api --hostname <host> 'projects/<id>/merge_requests/<n>' --jq '{state, merged_at}'

A merge request landed when its `state` is `merged`. GitLab keeps no reason for closing an issue, so the `wontfix` label carries it: a closed issue landed when it has no `wontfix` label, no `duplicate_of` and no `moved_to_id`.

**Claim age:**

    glab api --hostname <host> --paginate 'projects/<id>/issues/<n>/resource_label_events?per_page=100' --jq '.[] | select(.action == "add" and .label.name == "agent:claimed") | .created_at'

## Writing

**Labels.** Compare names exactly: a GitLab query for `bug` does not find `Bug`. The list includes the labels of the groups above, which serve as well as the project's own. Create the whole set before any issue gets a label: GitLab makes up a missing label, without its color and description, when an issue is given one.

    glab api --hostname <host> --paginate 'projects/<id>/labels?per_page=100' --jq '.[].name'
    glab label create -R <url> --name <name> --color '#<color>' --description "<description>"

**Change labels:**

    glab issue update <n> -R <url> --label <name> --unlabel <name>

**Comment:**

    glab issue note <n> -R <url> --message "$(cat <file>)"
