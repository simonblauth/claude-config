# GitLab

The counterparts of this skill's `gh` commands, for a repo whose `origin` is on GitLab. Name the project in every command: left to itself, `glab` takes the remote called `upstream` when the clone has one. `<url>` is `git remote get-url origin`, `<host>` is its host, and `<id>` is its path with the subgroups, without `.git` and with every `/` written `%2F`. Quote every path. An issue is `#N` there and a merge request `!N`, numbered separately.

**Preflight:** `glab auth status --hostname <host>`

**Visibility:** `glab api --hostname <host> 'projects/<id>' --jq .visibility`. Treat `internal` like `public`: every signed-in user of the instance reads it.

**Open merge requests**, then the files of one that may address a finding:

    glab api --hostname <host> --paginate 'projects/<id>/merge_requests?state=opened&per_page=100' --jq '.[] | {iid, title, description}'
    glab api --hostname <host> --paginate 'projects/<id>/merge_requests/<iid>/diffs?per_page=100' --jq '.[].new_path'

**Issues by label**, open and closed:

    glab api --hostname <host> --paginate 'projects/<id>/issues?labels=source:improve&state=all&per_page=100' --jq '.[] | {iid, title, state, labels, duplicate_of: ._links.closed_as_duplicate_of, moved_to_id, description}'

GitLab keeps no reason for closing an issue. A closed issue labelled `wontfix` was rejected. One with a `duplicate_of` or a `moved_to_id` is still tracked in the issue that field names: read that one and go by its state. Any other closed issue was completed.

A `--paginate` call can print some pages and then fail, for example on a rate limit. Use its output only when it exits 0, a status that is lost behind a pipe.

**Create an issue.** `--label` takes several names separated by commas, and GitLab creates a label the project lacks:

    glab issue create -R <url> --title "<title>" --label <names> --description-file <file> --yes
