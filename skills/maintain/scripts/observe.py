# /// script
# requires-python = ">=3.11"
# ///
"""Collect what a maintainer agent's wake has to decide on, as one JSON document.

    observe.py [--look]                       the state of every repo the charters cover
    observe.py window                         whether new work may start now (exit 0) or not (exit 1)
    observe.py record --served REPO...        mark repos as served by this wake
    observe.py record --audit KIND REPO SHA   mark an audit of KIND (improve, architecture) as done at SHA
    observe.py record --release REPO NUMBER   remember the issue that asks for a batched repo's release
    observe.py record --unstacked REPO NUMBER  remember that a wake dealt with the pull request below this
                                              one being gone
    observe.py record --verdict REPO NUMBER KIND
                                              remember the verdict (sent-back, escalated, ready, settled) on an
                                              open pull request, with its head commit and its base

Reads `[maintain]` in $XDG_CONFIG_HOME/claude-config/config.toml and keeps its own state in
$XDG_STATE_HOME/claude-config/maintain.json. It reads GitHub through `gh` and GitLab through `glab`, and
writes nothing there. A REPO is `owner/name` on GitHub and `host/group/name` on GitLab, subgroups included.

A wake runs only in the maintain workspace, so `observe` refuses any other directory. `--look` observes
from anywhere and leaves the state file alone.
"""

import argparse
from collections import Counter
import datetime
import functools
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tomllib
from urllib.parse import quote

DEFAULTS = {
    'charters': [],
    'max_runs': 4,
    'max_runs_per_repo': 2,
    'max_audits': 1,
    'window': None,
    'respect_quota': True,
    'workspace': '~/workspaces/maintain',
    'improve_lines': 1500,
    'improve_days': 14,
    'architecture_lines': 5000,
    'architecture_days': 60,
    'architecture_first': False,
    'audit_backlog': 3,
}
PIPELINE = {'needs-triage', 'needs-info', 'ready-for-agent', 'ready-for-human', 'wontfix'}
REPO = r'[\w.-]+(?:/[\w.-]+)+'
GITHUB = 'github.com'
NAME_FORMS = 'name the repo as owner/name on GitHub, or as host/group/name on GitLab, such as gitlab.com/group/name'


def config_path():
    return Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'claude-config' / 'config.toml'


def state_path():
    return Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local' / 'state') / 'claude-config' / 'maintain.json'


def load_config():
    path = config_path()
    table = tomllib.loads(path.read_text()).get('maintain', {}) if path.exists() else {}
    unknown = set(table) - set(DEFAULTS)
    if unknown:
        raise SystemExit(f'{path}: unknown [maintain] keys: {", ".join(sorted(unknown))}')
    return {**DEFAULTS, **table}


def load_state():
    path = state_path()
    return {'served': {}, 'audits': {}, 'verdicts': {}, 'releases': {}, **(json.loads(path.read_text()) if path.exists() else {})}


def save_state(state):
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2, sort_keys=True) + '\n')


class ReadFailed(Exception):
    """A forge call failed, so what it would have read is unknown, not absent."""


def call(*command, missing_ok=False):
    """Output of one `gh` or `glab` call. With `missing_ok`, None when the forge answers 404: the thing is not there.

    Every other failure raises, so a rate limit or an outage is never read as an empty answer.
    """
    try:
        out = subprocess.run(command, capture_output=True, text=True, errors='replace')
    except FileNotFoundError:
        raise ReadFailed(f'{command[0]} is not installed')
    if out.returncode == 0:
        return out.stdout
    if missing_ok and 'HTTP 404' in out.stderr:
        return None
    raise ReadFailed((out.stderr.strip().splitlines() or [f'{command[0]} failed'])[-1].strip())


def call_json(*command, missing_ok=False):
    out = call(*command, missing_ok=missing_ok)
    return None if out is None else json.loads(out)


def locate(text, host=GITHUB):
    """The host and path a repo name stands for, or None when it names no repo.

    A name starts with its host, or leaves it out and means `host`. GitHub paths are `owner/name`, and a
    GitHub owner has no dot, so a dotted owner there is a host with its group left out. A GitLab group can have
    one, and then its name needs the host in front.
    """
    first, _, rest = text.partition('/')
    if '.' in first and '/' in rest:
        host, text = first.lower(), rest
    parts = text.split('/')
    if len(parts) < 2 or not all(parts) or re.search(r'\s', text):
        return None
    if host == GITHUB and (len(parts) != 2 or '.' in parts[0]):
        return None
    return host, text


def full_name(text, host=GITHUB):
    """The one name this script uses for a repo: `owner/name` on GitHub, `host/group/name` elsewhere. None for no repo."""
    found = locate(text, host)
    return found and (found[1] if found[0] == GITHUB else '/'.join(found))


class GitHub:
    """What the observation reads from a GitHub repo. `GitLab` answers the same calls in the same shapes."""

    RAW = ('-H', 'Accept: application/vnd.github.raw')
    # author_association values that mean the author can push to the repo.
    ACCESS = {'OWNER', 'MEMBER', 'COLLABORATOR'}
    # GitHub lists at most this many changed files for one comparison, all on its first page.
    COMPARE_FILE_CAP = 300
    # Every place a person can write on a pull request: the conversation, a review's verdict and body, and
    # the comments on lines of the diff.
    WRITINGS = ('issues/{}/comments', 'pulls/{}/reviews', 'pulls/{}/comments')

    def __init__(self, repo):
        self.repo = repo

    @staticmethod
    def ping(host):
        try:
            call('gh', 'api', 'user', '--jq', '.login')
        except ReadFailed as failure:
            raise ReadFailed(f'gh cannot reach GitHub ({failure}): check `gh auth status`')

    def read(self, path, *flags, **options):
        return call_json('gh', 'api', f'repos/{self.repo}{path}', *flags, **options)

    def pages(self, path):
        """Every entry of a list, across all its pages."""
        pages = self.read(f'{path}{"&" if "?" in path else "?"}per_page=100', '--paginate', '--slurp')
        return [entry for page in pages for entry in page]

    def pulls(self, state, limit, fields, *flags):
        return call_json('gh', 'pr', 'list', '-R', self.repo, '--state', state, *flags, '--limit', limit, '--json', fields)

    def file(self, path, ref=None):
        """A file's text on `ref`, or on the default branch. None when it is not there."""
        at = f'?ref={ref}' if ref else ''
        return call('gh', 'api', f'repos/{self.repo}/contents/{path}{at}', *self.RAW, missing_ok=True)

    def info(self):
        return self.read('', '--jq', '{branch: .default_branch, archived: .archived}', missing_ok=True)

    def head(self, branch):
        return call('gh', 'api', f'repos/{self.repo}/commits/{branch}', '--jq', '.sha').strip()

    def open_pulls(self):
        return [{
            'number': pr['number'], 'title': pr['title'], 'draft': pr['isDraft'], 'body': pr['body'],
            'labels': [label['name'] for label in pr['labels']], 'base': pr['baseRefName'], 'head': pr['headRefName'],
            'sha': pr['headRefOid'], 'fork': pr['isCrossRepository'],
            'closes': [issue['number'] for issue in pr['closingIssuesReferences']],
        } for pr in self.pulls('open', '1000', 'number,title,isDraft,labels,baseRefName,headRefName,headRefOid,body,'
                               'isCrossRepository,closingIssuesReferences')]

    def has_open_pull(self, issue, open_pulls):
        """Whether an open pull request closes the issue."""
        return any(issue in pr['closes'] for pr in open_pulls)

    def pull(self, number):
        pr = call_json('gh', 'pr', 'view', number, '-R', self.repo, '--json', 'headRefOid,baseRefName')
        return {'sha': pr['headRefOid'], 'base': pr['baseRefName']}

    def merged_pulls(self, branch):
        """The last 100 pull requests merged into `branch`."""
        return [{'number': pr['number'], 'body': pr['body'], 'merged_at': pr['mergedAt']}
                for pr in self.pulls('merged', '100', 'number,body,mergedAt', '--base', branch)]

    def pulls_of(self, sha):
        """The pull requests that brought a commit."""
        return self.read(f'/commits/{sha}/pulls', '--jq', '[.[] | {number, merged_at}]')

    @staticmethod
    def written(entry):
        """One comment or review. `decides` marks a review whose verdict answers without any text."""
        # A review by a deleted account has no user.
        return {'author': (entry['user'] or {}).get('login', ''), 'body': entry['body'] or '',
                'at': entry.get('created_at') or entry.get('submitted_at') or '',
                'decides': entry.get('state') in ('APPROVED', 'CHANGES_REQUESTED')}

    def pull_writings(self, number):
        return [self.written(entry) for path in self.WRITINGS for entry in self.pages('/' + path.format(number))]

    def issue_comments(self, number):
        return [self.written(entry) for entry in self.pages(f'/issues/{number}/comments')]

    def open_issues(self):
        return [{
            'number': issue['number'], 'title': issue['title'], 'author': issue['user']['login'], 'body': issue['body'],
            'labels': [label['name'] for label in issue['labels']], 'comments': issue['comments'],
            'assigned': bool(issue['assignees']), 'association': issue['author_association'],
        } for issue in self.pages('/issues?state=open') if 'pull_request' not in issue]

    def can_push(self, issue):
        """Whether the issue's author can push to the repo."""
        return issue['association'] in self.ACCESS

    def has_contributed(self, issue):
        """Whether the issue's author has merged work in the repo."""
        return issue['association'] == 'CONTRIBUTOR'

    def churn(self, since, head):
        """Lines changed between two commits, None when `since` is gone from the repo.

        `cut` says why the line count is only a lower bound, and is None when the count is whole.
        """
        # `per_page` sizes the commit list, which this read does not need. The files are all on page one.
        churn = self.read(f'/compare/{since}...{head}?per_page=1', '--jq',
                          '{lines: ([.files[] | .additions + .deletions] | add // 0), files: (.files | length)}',
                          missing_ok=True)
        if churn is None:
            return None
        capped = churn['files'] >= self.COMPARE_FILE_CAP
        return {'lines': churn['lines'], 'cut': f'at least {self.COMPARE_FILE_CAP} files changed' if capped else None}

    def history(self, path, branch):
        """The last 20 commits that changed a file, newest first."""
        return self.read(f'/commits?path={path}&sha={branch}&per_page=20', '--jq',
                         '[.[] | {sha, date: .commit.committer.date}]')


class GitLab:
    """What the observation reads from a GitLab project, in the shapes `GitHub` answers in."""

    # The lowest access level that can push: developer.
    DEVELOPER = 30
    # GitLab records a review's verdict as a system note, without the reviewer's text.
    VERDICT_NOTES = ('approved this merge request', 'requested changes')
    # The most files `churn` counts itself. Each one costs two reads.
    OMITTED_DIFFS = 20

    def __init__(self, repo):
        self.host, path = locate(repo)
        self.project = f'projects/{quote(path, safe="")}'

    @staticmethod
    def ping(host):
        try:
            call('glab', 'api', '--hostname', host, 'user')
        except ReadFailed as failure:
            raise ReadFailed(f'glab cannot reach {host} ({failure}): check `glab auth status --hostname {host}`')

    def text(self, path, *flags, **options):
        return call('glab', 'api', '--hostname', self.host, self.project + path, *flags, **options)

    def read(self, path, **options):
        out = self.text(path, **options)
        return None if out is None else json.loads(out)

    def pages(self, path):
        """Every entry of a list, across all its pages."""
        # Without ndjson, glab prints one JSON array per page with nothing between them.
        out = self.text(f'{path}{"&" if "?" in path else "?"}per_page=100', '--paginate', '--output', 'ndjson')
        return [json.loads(line) for line in out.split('\n') if line.strip()]

    def file(self, path, ref='HEAD'):
        return self.text(f'/repository/files/{quote(path, safe="")}/raw?ref={ref}', missing_ok=True)

    def info(self):
        project = self.read('', missing_ok=True)
        return project and {'branch': project['default_branch'], 'archived': project['archived']}

    def head(self, branch):
        return self.read(f'/repository/commits/{quote(branch, safe="")}')['id']

    def open_pulls(self):
        return [{
            'number': mr['iid'], 'title': mr['title'], 'draft': mr['draft'], 'body': mr['description'],
            'labels': mr['labels'], 'base': mr['target_branch'], 'head': mr['source_branch'], 'sha': mr['sha'],
            'fork': mr['source_project_id'] != mr['target_project_id'],
        } for mr in self.pages('/merge_requests?state=opened')]

    def has_open_pull(self, issue, open_pulls):
        return any(mr['state'] == 'opened' for mr in self.pages(f'/issues/{issue}/closed_by'))

    def pull(self, number):
        mr = self.read(f'/merge_requests/{number}')
        return {'sha': mr['sha'], 'base': mr['target_branch']}

    def merged_pulls(self, branch):
        return [{'number': mr['iid'], 'body': mr['description'], 'merged_at': mr['merged_at']} for mr in self.read(
            f'/merge_requests?state=merged&target_branch={quote(branch, safe="")}&order_by=merged_at&per_page=100')]

    def pulls_of(self, sha):
        return [{'number': mr['iid'], 'merged_at': mr['merged_at']}
                for mr in self.read(f'/repository/commits/{sha}/merge_requests')]

    def notes(self, path):
        """What people wrote and decided. Every other system note records a change, such as of a label."""
        written = []
        for note in self.pages(f'{path}/notes'):
            decides = note['system'] and note['body'].startswith(self.VERDICT_NOTES)
            if decides or not note['system']:
                written.append({'author': note['author']['username'], 'body': '' if decides else note['body'],
                                'at': note['created_at'], 'decides': decides})
        return written

    def pull_writings(self, number):
        return self.notes(f'/merge_requests/{number}')

    def issue_comments(self, number):
        return self.notes(f'/issues/{number}')

    def open_issues(self):
        return [{
            'number': issue['iid'], 'title': issue['title'], 'author': issue['author']['username'],
            'body': issue['description'], 'labels': issue['labels'], 'comments': issue['user_notes_count'],
            'assigned': bool(issue['assignees']),
        } for issue in self.pages('/issues?state=opened')]

    @functools.cached_property
    def developers(self):
        return {member['username'].lower() for member in self.pages('/members/all')
                if member['access_level'] >= self.DEVELOPER}

    def can_push(self, issue):
        return issue['author'].lower() in self.developers

    def has_contributed(self, issue):
        author = quote(issue['author'], safe='')
        return bool(self.read(f'/merge_requests?state=merged&author_username={author}&per_page=1'))

    def churn(self, since, head):
        compared = self.read(f'/repository/compare?from={since}&to={head}', missing_ok=True)
        if compared is None:
            return None
        # GitLab leaves the diff of a large file out, and says so as `too_large` or `collapsed` from 18.4 on.
        omitted = [diff for diff in compared['diffs'] if diff.get('too_large') or diff.get('collapsed')]
        # A hunk's own header starts with `@@` and a binary file's diff with `Binary`, so neither counts.
        lines = sum(line.startswith(('+', '-')) for diff in compared['diffs'] for line in diff['diff'].split('\n'))
        if compared['compare_timeout'] or len(omitted) > self.OMITTED_DIFFS:
            return {'lines': lines, 'cut': 'more changed than GitLab shows in one comparison'}
        return {'lines': lines + sum(self.changed_lines(diff, since, head) for diff in omitted), 'cut': None}

    def changed_lines(self, diff, since, head):
        """Lines removed from and added to one file, whose diff GitLab left out. A line that only moved counts as neither."""
        old, new = (Counter((self.file(diff[path], ref) or '').splitlines())
                    for path, ref in (('old_path', since), ('new_path', head)))
        return ((old - new) + (new - old)).total()

    def history(self, path, branch):
        return [{'sha': commit['id'], 'date': commit['committed_date']} for commit in self.read(
            f'/repository/commits?path={quote(path, safe="")}&ref_name={quote(branch, safe="")}&per_page=20')]


def forge(repo):
    """The reads of one repo, given by its full name. Every host but github.com is a GitLab instance."""
    return (GitHub if locate(repo)[0] == GITHUB else GitLab)(repo)


@functools.cache
def outage(host):
    """Why a forge cannot be read at all, or None. Without this, a lost login would read as every charter missing."""
    try:
        (GitHub if host == GITHUB else GitLab).ping(host)
    except ReadFailed as failure:
        return str(failure)
    return None


def section(charter, heading):
    match = re.search(rf'^## {re.escape(heading)}\s*\n(.*?)(?=^## |\Z)', charter, re.M | re.S)
    return match.group(1) if match else ''


def field(text, name):
    match = re.search(rf'^{name}:\s*(.+)$', text, re.M)
    return match.group(1).strip() if match else None


class CharterError(Exception):
    """A charter says something this script cannot act on."""


def parse_charter(text, repo):
    """The parts of a charter this script acts on. The maintainer agent reads the rest itself.

    A repo or a login it names without a host is on the forge the charter is on.
    """
    host = locate(repo)[0]
    scope = section(text, 'Scope')
    # A repo line is a bullet that holds a repo and nothing else, so a bullet about merge order does not count.
    repos, unnamed = {}, []
    for repo_line in re.findall(rf'^\s*[-*]\s*`?({REPO})`?\s*$', scope, re.M):
        name = full_name(repo_line, host)
        if name:
            repos.setdefault(same(name), name)
        else:
            unnamed.append(repo_line)
    if not repos and not unnamed:
        repos = {same(repo): repo}
    autonomy = section(text, 'Autonomy')
    releases = (field(scope, 'Releases') or 'per change').replace('`', '').strip().lower()
    if releases not in ('per change', 'batched'):
        raise CharterError(f'Releases is `per change` or `batched`, not {releases!r}')
    levels, unscoped = {}, []
    for name, level in re.findall(rf'^\s*[-*]\s*`?({REPO})`?:\s*`?(merge|shadow)\b', autonomy, re.M):
        key = same(full_name(name, host) or name)
        if key not in repos:
            # The line may leave out a host that Scope spells out.
            homes = [listed for listed in repos if locate(listed)[1] == same(name)]
            if len(homes) != 1:
                unscoped.append(name)
                continue
            key = homes[0]
        levels[key] = level
    owners = field(scope, 'Owner') or ''
    hosts = sorted({locate(listed)[0] for listed in repos.values()})
    ownerless = [listed for listed in hosts if not logins(owners, listed, host)]
    default = re.search(r'\b(merge|shadow)\b', re.sub(rf'^\s*[-*]\s*`?{REPO}.*$', '', autonomy, flags=re.M))
    return {
        'host': host,
        'owner': owners,
        'requesters': (field(scope, 'Requesters') or 'owner').replace('`', ''),
        'releases': releases,
        'repos': list(repos.values()),
        'problems': [f'its Scope lists {entry}, which names no repo: {NAME_FORMS}' for entry in unnamed]
                    + [f'its Autonomy names {entry}, which its Scope does not list' for entry in unscoped]
                    + [f'its Owner line names no login on {listed}, so nobody counts as the owner there: '
                       f'add {listed}/<login>' for listed in ownerless],
        'autonomy': default.group(1) if default else 'shadow',
        'autonomy_by_repo': levels,
    }


def same(repo):
    """The key one repo has however its name is cased: both forges answer for every casing."""
    return repo.lower()


def logins(text, host, home):
    """The logins of a comma-separated charter line that belong to `host`.

    One name can be two people on two forges, so a login without a host counts only on `home`, the charter's forge.
    A login may stand in backticks and start with an `@`.
    """
    found = []
    for entry in text.split(','):
        at, _, name = entry.strip().strip('`').lstrip('@').rpartition('/')
        if name and (at.lower() or home) == host:
            found.append(name.lstrip('@'))
    return found


def owner_on(charter, repo):
    """The owner's login on the repo's forge, empty when the charter names none there."""
    return ', '.join(logins(charter['owner'], locate(repo)[0], charter['host']))


def fetch_charter(repo):
    """The repo's charter, or None when it has none."""
    down = outage(locate(repo)[0])
    if down:
        raise ReadFailed(down)
    return forge(repo).file('MAINTAINING.md')


def is_requester(issue, charter, repo, source):
    # Logins match without regard to case.
    rule, author = charter['requesters'].strip().lower(), issue['author'].lower()
    if author and author == owner_on(charter, repo).lower():
        return True
    if rule == 'owner':
        return False
    if rule == 'anyone with access':
        return source.can_push(issue)
    if rule == 'contributors':
        return source.can_push(issue) or source.has_contributed(issue)
    return author in logins(rule, locate(repo)[0], charter['host'])


def attributed(body):
    """Whether text starts with an attribution line, as the global instructions define it."""
    first = (body or '').lstrip().split('\n', 1)[0]
    return first.startswith('> *') and ' on behalf of ' in first


def owner_answered(written, owner):
    """Whether the owner wrote on an escalated pull request after the agent's last comment there.

    Agents post under the owner's account, so only writing without an attribution line is the owner's
    own. An approval or a request for changes answers without a body.
    """
    asked = max((entry['at'] for entry in written if attributed(entry['body'])), default='')
    return any((entry['body'].strip() or entry['decides']) and entry['author'] and entry['author'].lower() == owner.lower()
               and entry['at'] > asked and not attributed(entry['body']) for entry in written)


def reporter_replied(comments):
    """Whether the newest comment on a `needs-info` issue is a person's, not an agent's."""
    newest = max(comments, key=lambda entry: entry['at'])['body'] if comments else ''
    return bool(newest.strip()) and not attributed(newest) and not newest.lstrip().startswith('> *This was generated by AI')


def days_since(stamp, now):
    return (now - datetime.datetime.fromisoformat(stamp)).days


def audit_status(repo, kind, head, state, config, now, improve_backlog):
    """Whether churn makes an audit of `kind` due. Also sets the architecture baseline on first sight.

    Whether the repo is settled enough to start one is the wake's check, made when the audit would start.
    """
    last = state['audits'].setdefault(same(repo), {}).get(kind)
    if last is None and kind == 'architecture':
        # Architecture review counts churn from the first wake that saw the repo, not from its first commit.
        last = state['audits'][same(repo)][kind] = {'sha': head, 'date': now.isoformat(), 'baseline': True}
    if last is None:
        status = {'due': True, 'reason': 'never audited', 'scope': 'full'}
    elif last.get('baseline') and config['architecture_first']:
        # Only a baseline so far: the config asks for one full review before churn decides.
        status = {'due': True, 'reason': 'never reviewed', 'scope': 'full'}
    else:
        churn = {'lines': 0, 'cut': None}
        if last['sha'] != head:
            churn = forge(repo).churn(last['sha'], head)
        days = days_since(last['date'], now)
        lines = churn and churn['lines']
        status = {'since': last['sha'], 'lines': lines, 'days': days, 'scope': 'changes'}
        if churn is None:
            # Nothing can be compared against a commit the repo no longer has, so the audit starts over.
            status.update(due=True, reason='the last audited commit is gone from the repo', scope='full')
        elif days < config[f'{kind}_days']:
            status.update(due=False, reason=f'last audit {days} days ago, under {config[f"{kind}_days"]}')
        elif churn['cut']:
            # The line count is a lower bound, and what cuts it short is change enough.
            status.update(due=True, reason=f'{churn["cut"]} in {days} days')
        elif lines < config[f'{kind}_lines']:
            status.update(due=False, reason=f'{lines} changed lines, below {config[f"{kind}_lines"]}')
        else:
            status.update(due=True, reason=f'{lines} changed lines in {days} days')
    if status['due'] and improve_backlog >= config['audit_backlog']:
        status.update(due=False, reason=f'{improve_backlog} audit issues still open')
    return status


VERDICTS = ('sent-back', 'escalated', 'ready', 'settled')


def what_next(pr, record, default_branch, open_heads):
    """What a wake does with an agent's open pull request, and whether the one below it is gone.

    The wake's own record is its memory. Labels and comments alone do not say what the gate decided, and
    after the forge moves a pull request off a deleted base branch they do not say it was stacked. The two
    answers are separate facts: the one below can be gone whatever else is true of the pull request.
    """
    record = record or {}
    sits_on = pr['base'] if pr['base'] != default_branch else None
    below = next((base for base in (record.get('base'), pr['base']) if base and base != default_branch), None)
    below_gone = bool(below) and below not in open_heads and below not in record.get('unstacked', [])
    return what_follows(pr, record, sits_on, open_heads, below_gone), below_gone


def what_follows(pr, record, sits_on, open_heads, below_gone):
    if pr['parked']:
        return 'parked'
    if pr['waiting_on_owner']:
        return 'wait-owner'
    if pr['escalated']:
        return 'answered'
    if record.get('verdict') and record['sha'] == pr['sha']:
        if record['verdict'] == 'sent-back':
            return 'rerun'
        if record['verdict'] == 'settled':
            return 'settled'
        if sits_on and not below_gone:
            # Its base is either an open pull request's branch, or a closed one's that a wake has told the owner of.
            return 'wait-below' if sits_on in open_heads else 'wait-owner'
    return 'gate'


WAITS = ('parked', 'wait-owner', 'wait-below', 'settled')


def version_at(*places, parse=tomllib.loads):
    """A reader for one kind of version file: the first of `places`, each a path of keys, that holds a version.

    It answers None for a file that states no version there, and raises ValueError for one that does not parse.
    """
    def read(text):
        # npm accepts a byte order mark, and neither parser here does.
        document = parse(text.removeprefix('\ufeff'))
        for place in places:
            found = document
            for key in place:
                found = found.get(key) if isinstance(found, dict) else None
            if isinstance(found, str) and found.strip():
                return found
        return None
    return read


# Where each file at the repo root states the package's own version. The first file that states one is the repo's.
VERSION_FILES = {
    'Project.toml': version_at(['version']),
    'pyproject.toml': version_at(['project', 'version'], ['tool', 'poetry', 'version']),
    'Cargo.toml': version_at(['package', 'version'], ['workspace', 'package', 'version']),
    'package.json': version_at(['version'], parse=json.loads),
}
# Stands in for the version of a file that does not parse.
UNPARSED = object()


def unreleased(source, branch):
    """Numbers of the agent's pull requests merged since the repo's version last changed.

    None when no file of VERSION_FILES states a version. Reads the last 20 commits of the version file: when the
    version is older than those, the oldest of them stands in for the commit that changed it.
    """
    for path, read_version in VERSION_FILES.items():
        history = source.history(path, branch)
        if not history:
            continue

        def version(commit):
            text = source.file(path, commit['sha'])
            try:
                return None if text is None else read_version(text)
            except (ValueError, RecursionError):
                return UNPARSED

        current = version(history[0])
        if current in (None, UNPARSED):
            continue
        changed = history[0]
        for commit in history[1:]:
            found = version(commit)
            if found == current:
                changed = commit
            elif found is not UNPARSED:
                break
            # A commit whose file does not parse shows no change of the version. One that states none does.
        # The pull request that brought the change is released with it, and so is all that merged before it did.
        brought = source.pulls_of(changed['sha'])
        since = max([changed['date'], *(pr['merged_at'] for pr in brought if pr['merged_at'])], key=stamp)
        return sorted(pr['number'] for pr in source.merged_pulls(branch)
                      if attributed(pr['body']) and stamp(pr['merged_at']) > stamp(since)
                      and pr['number'] not in {pr['number'] for pr in brought})
    return None


def stamp(text):
    return datetime.datetime.fromisoformat(text.replace('Z', '+00:00'))


def observe_repo(repo, charter, charter_repo, state, config, now):
    source = forge(repo)
    info = source.info()
    if info is None:
        return {'repo': repo, 'error': 'cannot read the repo'}
    if info['archived']:
        return {'repo': repo, 'error': 'archived'}
    head = source.head(info['branch'])

    prs = []
    open_prs = source.open_pulls()
    open_heads = {pr['head'] for pr in open_prs if not pr['fork']}
    # A record outlives its pull request only until the next observation.
    records = state['verdicts'][same(repo)] = {
        number: record for number, record in state['verdicts'].get(same(repo), {}).items()
        if int(number) in {pr['number'] for pr in open_prs}}
    for pr in open_prs:
        labels = pr['labels']
        agent = attributed(pr['body']) and not pr['fork']
        escalated = 'ready-for-human' in labels
        record = records.get(str(pr['number']))
        prs.append({
            'number': pr['number'], 'title': pr['title'], 'base': pr['base'], 'head': pr['head'], 'sha': pr['sha'],
            'agent': agent, 'draft': pr['draft'], 'hold': 'hold' in labels,
            'stacked': pr['base'] != info['branch'], 'escalated': escalated,
            # The gate leaves a draft or a held pull request alone, so a wake has nothing to do on it.
            'parked': agent and (pr['draft'] or 'hold' in labels),
            # The question is asked and the owner has not answered: the next wake has nothing to add.
            'waiting_on_owner': (agent and escalated
                                 and not owner_answered(source.pull_writings(pr['number']), owner_on(charter, repo))),
        })
        prs[-1]['next'], prs[-1]['below_gone'] = (
            what_next(prs[-1], record, info['branch'], open_heads) if agent else (None, False))

    issues = {'untriaged': [], 'replied': [], 'ready': [], 'claimed': [], 'waiting_on_owner': [],
              'waiting_on_reporter': [], 'unsorted': []}
    improve_backlog, open_issues = 0, set()
    for issue in source.open_issues():
        open_issues.add(issue['number'])
        labels = {label.lower() for label in issue['labels']}
        entry = {
            'number': issue['number'], 'title': issue['title'], 'author': issue['author'],
            'requester': is_requester(issue, charter, repo, source),
            'agent_filed': attributed(issue['body']),
        }
        if labels & {'source:improve', 'source:architecture'}:
            improve_backlog += 1
        if 'agent:claimed' in labels:
            issues['claimed'].append(entry)
        elif not labels or 'needs-triage' in labels:
            # Dispatch's triage takes exactly these: an issue with no label at all, or with `needs-triage`.
            issues['untriaged'].append(entry)
        elif not labels & PIPELINE:
            # Labelled, but with none of the pipeline's labels: triage does not pick it up.
            issues['unsorted'].append(entry)
        elif 'needs-info' in labels:
            replied = bool(issue['comments']) and reporter_replied(source.issue_comments(issue['number']))
            issues['replied' if replied else 'waiting_on_reporter'].append(entry)
        elif 'ready-for-agent' in labels:
            if issue['assigned']:
                continue
            issues['ready'].append(entry)
        elif 'ready-for-human' in labels:
            issues['waiting_on_owner'].append(entry)

    agent_prs = [pr for pr in prs if pr['agent'] and (pr['next'] not in WAITS or pr['below_gone'] and not pr['parked'])]
    audits = {kind: audit_status(repo, kind, head, state, config, now, improve_backlog)
              for kind in ('improve', 'architecture')}
    work = bool(agent_prs or issues['untriaged'] or issues['replied'] or issues['ready']
                or any(audit['due'] for audit in audits.values()))
    # A release takes a wake of its own, decided here: nothing else of the agent's is in flight, so nothing
    # merges between this list and the release. Without it a later wake would pass the repo by.
    waits_for_release = unreleased(source, info['branch']) if charter['releases'] == 'batched' else []
    # Unknown is not empty: without a version nothing is ever due, and only the owner can change that.
    no_version = {'no_version': True} if waits_for_release is None else {}
    waits_for_release = waits_for_release or []
    # The issue a wake asked for the release with holds the next one back for as long as it is open.
    release_issue = state['releases'].get(same(repo))
    if release_issue not in open_issues:
        release_issue = state['releases'].pop(same(repo), None) and None
    # A pull request a wake writes nothing on, such as a draft or a settled one, holds no release back.
    in_flight = any(pr['agent'] and pr['next'] not in ('parked', 'settled') for pr in prs)
    release_due = bool(waits_for_release) and not work and not in_flight and release_issue is None
    # A claimed release issue with no pull request may be a run that died: only a wake that looks can tell.
    release_stuck = (release_issue in {entry['number'] for entry in issues['claimed']}
                     and not source.has_open_pull(release_issue, open_prs))
    work = work or release_due or release_stuck
    return {
        'repo': repo, 'charter': charter_repo, 'owner': owner_on(charter, repo), 'requesters': charter['requesters'],
        'releases': charter['releases'], 'unreleased': waits_for_release, 'release_due': release_due, 'release_issue': release_issue,
        **no_version,
        'autonomy': charter['autonomy_by_repo'].get(same(repo), charter['autonomy']),
        'default_branch': info['branch'], 'head': head, 'last_served': state['served'].get(same(repo)),
        'quiet': not work, 'pull_requests': prs, 'issues': issues, 'audits': audits,
    }


def observe(config, state, now):
    charters, covered, errors, unusable = {}, {}, [], set()
    named = {written: full_name(written) for written in config['charters']}
    outages = {outage(locate(name)[0]) for name in named.values() if name}
    if outages and None not in outages:
        raise SystemExit('\n'.join(sorted(outages)))
    for written, charter_repo in named.items():
        if charter_repo is None:
            errors.append({'charter': written, 'error': f'names no repo: {NAME_FORMS}'})
            continue
        try:
            text = fetch_charter(charter_repo)
        except ReadFailed as failure:
            errors.append({'charter': charter_repo, 'error': f'cannot read its MAINTAINING.md: {failure}'})
            unusable.add(same(charter_repo))
            continue
        if text is None:
            errors.append({'charter': charter_repo, 'error': 'no MAINTAINING.md on the default branch'})
            continue
        try:
            charters[same(charter_repo)] = (charter_repo, parse_charter(text, charter_repo))
        except CharterError as failure:
            errors.append({'charter': charter_repo, 'error': str(failure)})
            unusable.add(same(charter_repo))
    for source, charter in charters.values():
        errors += [{'charter': source, 'error': problem} for problem in charter['problems']]
        for repo in charter['repos']:
            if same(repo) in covered and same(repo) not in charters:
                errors.append({'charter': source, 'error': f'{repo} is already covered by {covered[same(repo)][2]}'})
                continue
            covered.setdefault(same(repo), (repo, charter, source))
    repos = []
    for key, (repo, charter, source) in covered.items():
        # A repo's own charter replaces a shared one for that repo, whether or not the config names it.
        if key in unusable:
            # Its own charter is there and already reported: the shared one does not stand in for it.
            continue
        if key in charters:
            repo, charter = charters[key]
            source = repo
        elif same(repo) != same(source):
            try:
                own = fetch_charter(repo)
            except ReadFailed as failure:
                # Unread is not absent: the shared charter must not stand in for an own one that may say less.
                errors.append({'charter': repo, 'error': f'cannot read its MAINTAINING.md: {failure}'})
                continue
            if own is not None:
                try:
                    charter, source = parse_charter(own, repo), repo
                except CharterError as failure:
                    errors.append({'charter': repo, 'error': str(failure)})
                    continue
                errors += [{'charter': source, 'error': problem} for problem in charter['problems']]
        if same(repo) not in map(same, charter['repos']):
            # Every observed repo is named by the Scope of the charter that governs it.
            errors.append({'charter': source, 'error': f'its Scope does not list {repo}, so no charter governs {repo}'})
            continue
        try:
            repos.append(observe_repo(repo, charter, source, state, config, now))
        except ReadFailed as failure:
            repos.append({'repo': repo, 'error': f'cannot read the repo: {failure}'})
    # Longest unserved first, so a wake that a limit cuts short does not starve the same repos.
    repos.sort(key=lambda entry: entry.get('last_served') or '')
    return {
        'now': now.isoformat(timespec='seconds'),
        'budget': {key: config[key] for key in ('max_runs', 'max_runs_per_repo', 'max_audits', 'window', 'respect_quota')},
        'report': str(state_path().parent / 'maintain-wakes' / f'{now.astimezone():%Y-%m-%d-%H%M}.md'),
        'errors': errors,
        'repos': repos,
    }


def in_window(window, now):
    """Whether `now` lies in the `[start, end]` window of local clock times. No window means always."""
    if not window:
        return True
    start, end = (datetime.time.fromisoformat(value) for value in window)
    clock = now.astimezone().time()
    return start <= clock < end if start <= end else clock >= start or clock < end


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command')
    parser.add_argument('--look', action='store_true')
    # SUPPRESS keeps the subcommand's absent flag from resetting one given before it.
    commands.add_parser('observe').add_argument('--look', action='store_true', default=argparse.SUPPRESS)
    commands.add_parser('window')
    record = commands.add_parser('record')
    record.add_argument('--served', nargs='+', metavar='REPO')
    record.add_argument('--audit', nargs=3, metavar=('KIND', 'REPO', 'SHA'))
    record.add_argument('--verdict', nargs=3, metavar=('REPO', 'NUMBER', 'KIND'))
    record.add_argument('--unstacked', nargs=2, metavar=('REPO', 'NUMBER'))
    record.add_argument('--release', nargs=2, metavar=('REPO', 'NUMBER'))
    args = parser.parse_args(argv)
    config, state = load_config(), load_state()
    now = datetime.datetime.now(datetime.timezone.utc)

    if args.command == 'window':
        allowed = in_window(config['window'], now)
        print('new work may start' if allowed else f'outside the window {config["window"]}: start nothing new')
        return 0 if allowed else 1
    if args.command == 'record':
        # A wake looks a record up by the full name, so one stored under a bare name is never found.
        for group, places in ((args.served, range(len(args.served or []))), (args.audit, [1]), (args.verdict, [0]),
                              (args.unstacked, [0]), (args.release, [0])):
            for at in places if group else ():
                name = full_name(group[at])
                if name is None:
                    parser.error(f'{group[at]}: {NAME_FORMS}, so nothing is recorded')
                group[at] = name
        for repo in args.served or []:
            state['served'][same(repo)] = now.isoformat(timespec='seconds')
        if args.audit:
            kind, repo, sha = args.audit
            if kind not in ('improve', 'architecture'):
                parser.error(f'unknown audit kind {kind}')
            state['audits'].setdefault(same(repo), {})[kind] = {'sha': sha, 'date': now.isoformat(timespec='seconds')}
        if args.release:
            state['releases'][same(args.release[0])] = int(args.release[1])
        if args.verdict and args.verdict[2] not in VERDICTS:
            parser.error(f'unknown verdict {args.verdict[2]}: one of {", ".join(VERDICTS)}')
        for repo, number, *verdict in filter(None, (args.verdict, args.unstacked)):
            try:
                pr = forge(repo).pull(number)
            except ReadFailed as failure:
                raise SystemExit(f'cannot read {repo}#{number}, so nothing is recorded: {failure}')
            entry = state['verdicts'].setdefault(same(repo), {}).setdefault(str(int(number)), {})
            if verdict:
                entry.update(verdict=verdict[0], sha=pr['sha'], base=pr['base'])
            else:
                # Whichever branch the pull request below it had: the remembered base or the current one.
                entry['unstacked'] = [base for base in (entry.get('base'), pr['base']) if base]
        save_state(state)
        return 0
    if not config['charters']:
        raise SystemExit(f'{config_path()}: [maintain] charters lists no repo')
    look = args.look
    workspace = Path(config['workspace']).expanduser().resolve()
    if not look and Path.cwd().resolve() != workspace:
        raise SystemExit(f'not a wake: wakes run only in the maintain workspace, {workspace}')
    result = observe(config, state, now)
    if not look:
        save_state(state)
    json.dump(result, sys.stdout, indent=2)
    print()
    return 0


if __name__ == '__main__':
    sys.exit(main())
