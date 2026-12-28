# GitLab

Read commands verified against `glab` 1.141.0 and the gitlab.com REST API. The writing ones are taken from `glab`'s help.

For the repo `gitlab.com/acme/tools/parser`:

- `<host>` is `gitlab.com`. Pass it on every `glab api` call.
- `<id>` is the path without the host, with each `/` as `%2F`: `acme%2Ftools%2Fparser`
- `<url>` is `https://` and the full name, for `-R`

Quote every path. A `--paginate` call can print some pages and then fail, for example on a rate limit: use its output only when it exits 0, a status that is lost behind a pipe.

A "CI workflow" is `.gitlab-ci.yml` and every file it includes.

**Open pull requests:**

    glab api --hostname <host> --paginate 'projects/<id>/merge_requests?state=opened&per_page=100' --jq '.[] | {iid, title, draft, labels, author: .author.username, source_project_id, target_project_id}'

**One pull request** takes four reads. The last two list its files with their diffs, and its comments:

    glab api --hostname <host> 'projects/<id>/merge_requests/<n>' --jq '{title, description, state, draft, labels, target_branch, sha, source_project_id, target_project_id, has_conflicts, detailed_merge_status, squash_on_merge, head_pipeline: (.head_pipeline | {sha, status, ref})}'
    glab api --hostname <host> --paginate 'projects/<id>/merge_requests/<n>/closes_issues?per_page=100' --jq '.[].iid'
    glab api --hostname <host> --paginate 'projects/<id>/merge_requests/<n>/diffs?per_page=100' --jq '.[] | {old_path, new_path, too_large, collapsed, added: ([.diff | split("\n")[] | select(startswith("+"))] | length), removed: ([.diff | split("\n")[] | select(startswith("-"))] | length)}'
    glab api --hostname <host> --paginate 'projects/<id>/merge_requests/<n>/notes?per_page=100' --jq '.[] | {system, created_at, author: .author.username, body}'

- The head commit is `sha`. The branch is in a fork when `source_project_id` and `target_project_id` differ.
- A file that is `too_large` or `collapsed` comes without its diff, so its line counts read 0. Read it from the clone.
- **Checks.** They passed when `head_pipeline.status` is `success` on the head commit. `created`, `waiting_for_resource`, `preparing`, `waiting_for_callback`, `pending`, `running` and `scheduled` are still running. Every other status did not pass. A `head_pipeline` with null fields means that no pipeline ran: no check failed, and the charter's `What green means` decides whether one had to run. When `head_pipeline.sha` is not `sha`, look at `ref`: a pipeline on `refs/merge-requests/<n>/merge` or `/train` ran on a merge of the head commit, not on the commit itself. Any other mismatch is a pipeline of an older commit: wait.
- **Merges cleanly.** `detailed_merge_status` answers. `conflict` and `need_rebase` are a conflict. `checking`, `unchecked`, `preparing` and `approvals_syncing` mean no answer yet. `mergeable` is clean. Any other value, such as `not_approved` or `discussions_not_resolved`, is a rule of the project that holds the merge back: decide the merge request on its content, and turn a merge verdict into an escalation that names the value.

**Merge.** Pass both flags every time. Without `--auto-merge=false`, `glab` turns auto-merge on while a pipeline runs, and `--sha` makes GitLab refuse a commit the gate did not decide on. Add `--squash` when `squash_on_merge` is true. Leave out `--rebase`, which writes new commits.

    glab mr merge <n> -R <url> --auto-merge=false --sha <sha> --yes

**Merge state.** Merged is `merged`:

    glab api --hostname <host> 'projects/<id>/merge_requests/<n>' --jq '{state, merge_commit_sha, squash_commit_sha}'

The checks of the default branch after a merge are its newest pipeline. Wait until its `sha` is the branch's head:

    glab api --hostname <host> 'projects/<id>/pipelines/latest?ref=<default>' --jq '{sha, status}'

**Change the base:**

    glab mr update <n> -R <url> --target-branch <default> --yes

**Comment and label.** `--resolvable=false` keeps the comment from blocking the merge where the project requires resolved threads:

    glab mr note create <n> -R <url> --resolvable=false < <file>
    glab mr update <n> -R <url> --label <name> --unlabel <name> --yes

**File an issue:**

    glab issue create -R <url> --title '<title>' --label <name> --description-file <file> --yes
