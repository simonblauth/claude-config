import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent.parent / 'skills' / 'maintain' / 'scripts' / 'observe.py'

# A stand-in for `gh`: answers each call from a JSON table keyed by the joined arguments.
FAKE_GH = '''#!/usr/bin/env python3
import json, os, sys
table = json.load(open(os.environ['FAKE_GH']))
key = ' '.join(sys.argv[1:])
if key not in table:
    sys.stderr.write('gh: Not Found (HTTP 404): no answer for: ' + key + chr(10))
    sys.exit(1)
answer = table[key]
if isinstance(answer, dict) and 'fails' in answer:
    sys.stderr.write(answer['fails'] + chr(10))
    sys.exit(1)
sys.stdout.write(answer if isinstance(answer, str) else json.dumps(answer))
'''

# A stand-in for `glab`, which prints a 404's body on stdout and pages as one JSON document per line.
FAKE_GLAB = '''#!/usr/bin/env python3
import json, os, sys
table = json.load(open(os.environ['FAKE_GLAB']))
key = ' '.join(sys.argv[1:])
if key not in table:
    sys.stdout.write('{"message":"404 Not Found"}')
    sys.stderr.write('glab: 404 Not Found (HTTP 404)' + chr(10) + 'no answer for: ' + key + chr(10))
    sys.exit(1)
answer = table[key]
if isinstance(answer, dict) and 'fails' in answer:
    sys.stderr.write(answer['fails'] + chr(10))
    sys.exit(1)
if '--paginate' in sys.argv:
    answer = ''.join(json.dumps(entry) + chr(10) for entry in answer)
sys.stdout.write(answer if isinstance(answer, str) else json.dumps(answer))
'''

RAW = '-H Accept: application/vnd.github.raw'
COMMENTS = 'api repos/{}/issues/{}/comments?per_page=100 --paginate --slurp'
INLINE = 'api repos/{}/pulls/{}/comments?per_page=100 --paginate --slurp'
REVIEWS = 'api repos/{}/pulls/{}/reviews?per_page=100 --paginate --slurp'
COMPARE = ('api repos/{}/compare/{}...{}?per_page=1 '
           '--jq {{lines: ([.files[] | .additions + .deletions] | add // 0), files: (.files | length)}}')
HISTORY = 'api repos/{}/commits?path={}&sha=main&per_page=20 --jq [.[] | {{sha, date: .commit.committer.date}}]'
PR_FIELDS = 'number,title,isDraft,labels,baseRefName,headRefName,headRefOid,body,isCrossRepository,closingIssuesReferences'
VERSION_FILES = ('Project.toml', 'pyproject.toml', 'Cargo.toml', 'package.json')
LINE = '> *Claude (opus) on behalf of Ada, running issue-to-pr in a dispatched run.*\n\n'

FLEET = '''# Maintaining the fleet

## Scope
Owner: @ada
Requesters: anyone with access
- acme/parser
- acme/units

## Autonomy
merge
- acme/units: shadow
'''


def issue(number, labels=(), login='ada', association='OWNER', body='', comments=0, assignees=()):
    return {
        'number': number, 'title': f'issue {number}', 'labels': [{'name': name} for name in labels],
        'user': {'login': login}, 'author_association': association, 'body': body, 'comments': comments,
        'assignees': list(assignees),
    }


def wrote(login, body, at, state=None):
    """One comment or review as the API returns it. Reviews carry `submitted_at` and a state."""
    entry = {'user': {'login': login}, 'body': body}
    entry.update({'submitted_at': at, 'state': state} if state else {'created_at': at})
    return entry


def pull(number, body=LINE, base='main', labels=(), draft=False, fork=False, sha=None, closes=()):
    return {
        'number': number, 'title': f'pr {number}', 'isDraft': draft, 'labels': [{'name': name} for name in labels],
        'baseRefName': base, 'headRefName': f'branch-{number}', 'headRefOid': sha or f'sha-{number}', 'body': body,
        'isCrossRepository': fork, 'closingIssuesReferences': [{'number': closed} for closed in closes],
    }


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        (self.base / 'bin').mkdir()
        for name, script in (('gh', FAKE_GH), ('glab', FAKE_GLAB)):
            fake = self.base / 'bin' / name
            fake.write_text(script.replace('#!/usr/bin/env python3', f'#!{sys.executable}'))
            fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
        self.table: dict[str, object] = {'api user --jq .login': 'ada\n'}
        self.lab: dict[str, object] = {}
        self.config('charters = ["acme/maintaining"]')
        self.answer('acme/maintaining', FLEET)

    def config(self, body):
        path = self.base / 'config' / 'claude-config' / 'config.toml'
        path.parent.mkdir(parents=True, exist_ok=True)
        self.workspace = self.base / 'maintain'
        self.workspace.mkdir(exist_ok=True)
        path.write_text(f'[maintain]\nworkspace = "{self.workspace}"\n{body}\n')

    def answer(self, charter_repo, charter):
        self.table[f'api repos/{charter_repo}/contents/MAINTAINING.md {RAW}'] = charter

    def repo(self, name, prs=(), issues=(), head='h1', archived=False):
        self.table[f'api repos/{name} --jq {{branch: .default_branch, archived: .archived}}'] = {
            'branch': 'main', 'archived': archived}
        self.table[f'api repos/{name}/commits/main --jq .sha'] = head + '\n'
        self.table[f'pr list -R {name} --state open --limit 1000 --json {PR_FIELDS}'] = list(prs)
        self.table[f'api repos/{name}/issues?state=open&per_page=100 --paginate --slurp'] = [list(issues)]
        for path in VERSION_FILES:
            self.table[HISTORY.format(name, path)] = []

    def versions(self, name, history, merged=(), brought=(), path='Project.toml',
                 text='name = "x"\nversion = "{}"\n'):
        """The repo's version file, newest commit first as (sha, date, version), and its merged pull requests.

        `text` is the file with `{}` for the version. A commit without a version gets a file that states none.
        """
        self.table[HISTORY.format(name, path)] = [{'sha': sha, 'date': date} for sha, date, _ in history]
        for sha, _, version in history:
            self.table[f'api repos/{name}/contents/{path}?ref={sha} {RAW}'] = (
                text.replace('{}', version) if version else 'name = "x"\n')
        self.table[f'api repos/{name}/commits/{history[0][0]}/pulls --jq [.[] | {{number, merged_at}}]'] = list(brought)
        for sha, _, _ in history[1:]:
            self.table[f'api repos/{name}/commits/{sha}/pulls --jq [.[] | {{number, merged_at}}]'] = list(brought)
        self.table[f'pr list -R {name} --state merged --base main --limit 100 --json number,body,mergedAt'] = [
            {'number': number, 'body': body, 'mergedAt': at} for number, body, at in merged]

    def nothing_written(self, name, number):
        for path in (COMMENTS, REVIEWS, INLINE):
            self.table[path.format(name, number)] = [[]]

    def state(self):
        return json.loads((self.base / 'state' / 'claude-config' / 'maintain.json').read_text())

    def run_script(self, *args, check=True, cwd=None, path=None):
        (self.base / 'gh.json').write_text(json.dumps(self.table))
        (self.base / 'glab.json').write_text(json.dumps(self.lab))
        env = {
            **os.environ, 'PATH': path or f'{self.base / "bin"}{os.pathsep}{os.environ["PATH"]}',
            'FAKE_GH': str(self.base / 'gh.json'), 'FAKE_GLAB': str(self.base / 'glab.json'), 'XDG_CONFIG_HOME': str(self.base / 'config'),
            'XDG_STATE_HOME': str(self.base / 'state'),
        }
        out = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env=env,
                             cwd=cwd or self.workspace)
        if check:
            self.assertEqual(out.returncode, 0, out.stderr)
        return out

    def observe(self):
        result = json.loads(self.run_script().stdout)
        return result, {entry['repo']: entry for entry in result['repos']}


class ObserveTests(Fixture):
    def test_fleet_charter_covers_its_repos_with_per_repo_autonomy(self):
        self.repo('acme/parser')
        self.repo('acme/units')
        result, repos = self.observe()
        self.assertEqual(result['errors'], [])
        self.assertEqual(set(repos), {'acme/parser', 'acme/units'})
        self.assertEqual(repos['acme/parser']['autonomy'], 'merge')
        self.assertEqual(repos['acme/units']['autonomy'], 'shadow')
        self.assertEqual(repos['acme/parser']['charter'], 'acme/maintaining')
        self.assertEqual(repos['acme/parser']['owner'], 'ada')

    def test_own_charter_replaces_the_fleet_charter(self):
        self.repo('acme/parser')
        self.repo('acme/units')
        self.answer('acme/parser', '## Scope\nOwner: grace\n\n## Autonomy\nshadow\n')
        _, repos = self.observe()
        self.assertEqual(repos['acme/parser']['charter'], 'acme/parser')
        self.assertEqual(repos['acme/parser']['owner'], 'grace')
        self.assertEqual(repos['acme/parser']['autonomy'], 'shadow')
        self.assertEqual(repos['acme/parser']['requesters'], 'owner')

    def test_own_charter_named_in_the_config_wins_without_an_error(self):
        for charters in ('["acme/maintaining", "acme/parser"]', '["acme/parser", "acme/maintaining"]'):
            with self.subTest(charters=charters):
                self.config(f'charters = {charters}')
                self.repo('acme/parser')
                self.repo('acme/units')
                self.answer('acme/parser', '## Scope\nOwner: grace\n\n## Autonomy\nshadow\n')
                result, repos = self.observe()
                self.assertEqual(result['errors'], [])
                self.assertEqual(repos['acme/parser']['charter'], 'acme/parser')
                self.assertEqual(repos['acme/units']['charter'], 'acme/maintaining')

    def test_own_charter_whose_list_leaves_its_repo_out_is_an_error(self):
        own = '## Scope\nOwner: grace\n- acme/cli\n\n## Autonomy\nshadow\n'
        for charters in ('["acme/maintaining", "acme/parser"]', '["acme/parser", "acme/maintaining"]', '["acme/maintaining"]'):
            with self.subTest(charters=charters):
                self.config(f'charters = {charters}')
                self.answer('acme/parser', own)
                for name in ('acme/parser', 'acme/units', 'acme/cli'):
                    self.repo(name)
                result, repos = self.observe()
                self.assertNotIn('acme/parser', repos)
                [error] = result['errors']
                self.assertEqual(error['charter'], 'acme/parser')
                self.assertIn('does not list acme/parser', error['error'])
                self.assertEqual(repos['acme/units']['charter'], 'acme/maintaining')
                self.assertEqual('acme/cli' in repos, 'acme/parser' in charters)

    def test_an_own_charter_that_cannot_be_read_is_an_error_not_an_absent_charter(self):
        self.repo('acme/parser')
        self.repo('acme/units')
        self.answer('acme/parser', {'fails': 'gh: Bad Gateway (HTTP 502)'})
        result, repos = self.observe()
        self.assertEqual(set(repos), {'acme/units'})
        [error] = result['errors']
        self.assertEqual(error['charter'], 'acme/parser')
        self.assertIn('HTTP 502', error['error'])

    def test_a_configured_charter_that_cannot_be_read_says_why(self):
        self.answer('acme/maintaining', {'fails': 'gh: Bad Gateway (HTTP 502)'})
        result, repos = self.observe()
        self.assertEqual(repos, {})
        self.assertIn('HTTP 502', result['errors'][0]['error'])

    def test_two_shared_charters_listing_one_repo_is_an_error(self):
        self.config('charters = ["acme/maintaining", "acme/other"]')
        self.answer('acme/other', '## Scope\nOwner: ada\n- acme/units\n- acme/io\n\n## Autonomy\nmerge\n')
        for name in ('acme/parser', 'acme/units', 'acme/io'):
            self.repo(name)
        result, repos = self.observe()
        self.assertEqual(repos['acme/units']['charter'], 'acme/maintaining')
        self.assertEqual(repos['acme/io']['charter'], 'acme/other')
        self.assertEqual([error['charter'] for error in result['errors']], ['acme/other'])
        self.assertIn('acme/units', result['errors'][0]['error'])

    def test_scope_takes_only_bare_repo_bullets_once_each(self):
        self.answer('acme/maintaining', FLEET.replace('- acme/units\n', '- `acme/units`\n- acme/units\n- acme/units before acme/parser\n'))
        self.repo('acme/parser')
        self.repo('acme/units')
        result, repos = self.observe()
        self.assertEqual(result['errors'], [])
        self.assertEqual(set(repos), {'acme/parser', 'acme/units'})

    def test_a_repo_is_one_repo_however_its_name_is_cased(self):
        self.config('charters = ["acme/maintaining", "Acme/Other", "ACME/Parser"]')
        self.answer('acme/maintaining', FLEET.replace('- acme/units\n', '- acme/units\n- Acme/Units\n')
                    .replace('- acme/units: shadow', '- ACME/units: shadow'))
        self.answer('Acme/Other', '## Scope\nOwner: ada\n- Acme/Units\n\n## Autonomy\nmerge\n')
        self.answer('ACME/Parser', '## Scope\nOwner: grace\n\n## Autonomy\nshadow\n')
        self.repo('ACME/Parser')
        self.repo('acme/units')
        self.run_script('record', '--served', 'Acme/Units')
        self.run_script('record', '--audit', 'improve', 'ACME/UNITS', 'h1')
        result, repos = self.observe()
        self.assertEqual(set(repos), {'ACME/Parser', 'acme/units'})
        self.assertEqual(repos['ACME/Parser']['owner'], 'grace')
        self.assertEqual(repos['acme/units']['autonomy'], 'shadow')
        self.assertIsNotNone(repos['acme/units']['last_served'])
        self.assertFalse(repos['acme/units']['audits']['improve']['due'])
        self.assertEqual([error['charter'] for error in result['errors']], ['Acme/Other'])

    def test_owner_and_requesters_ignore_backticks_and_letter_case(self):
        people = [issue(1, login='ada', association='NONE'), issue(2, login='Bob', association='NONE'),
                  issue(3, login='cy', association='CONTRIBUTOR')]
        for line, requesters in (('`contributors`', [1, 3]), ('`bob`, @CY', [1, 2, 3]), ('Owner', [1])):
            with self.subTest(line=line):
                self.answer('acme/maintaining', FLEET.replace('@ada', '`@Ada`').replace('anyone with access', line))
                self.repo('acme/parser', issues=people)
                self.repo('acme/units')
                _, repos = self.observe()
                self.assertEqual(repos['acme/parser']['owner'], 'Ada')
                got = [entry['number'] for entry in repos['acme/parser']['issues']['untriaged'] if entry['requester']]
                self.assertEqual(got, requesters)

    def test_releases_are_per_change_unless_the_charter_batches_them(self):
        self.repo('acme/parser')
        self.repo('acme/units')
        self.assertEqual(self.observe()[1]['acme/parser']['releases'], 'per change')
        self.answer('acme/maintaining', FLEET.replace('Requesters:', 'Releases: `Batched`\nRequesters:'))
        self.assertEqual(self.observe()[1]['acme/parser']['releases'], 'batched')
        self.answer('acme/maintaining', FLEET.replace('Requesters:', 'Releases: weekly\nRequesters:'))
        result, repos = self.observe()
        self.assertEqual(repos, {})
        self.assertIn('Releases', result['errors'][0]['error'])

    def test_a_bad_own_charter_is_one_error_and_the_shared_one_does_not_stand_in(self):
        bad = '## Scope\nOwner: ada\nReleases: weekly\n- acme/parser\n\n## Autonomy\nmerge\n'
        for charters in ('"acme/maintaining"', '"acme/maintaining", "acme/parser"'):
            with self.subTest(charters=charters):
                self.config(f'charters = [{charters}]')
                self.answer('acme/parser', bad)
                self.repo('acme/parser')
                self.repo('acme/units')
                result, repos = self.observe()
                self.assertEqual(list(repos), ['acme/units'])
                self.assertEqual([error['charter'] for error in result['errors']], ['acme/parser'])
        self.table[f'api repos/acme/parser/contents/MAINTAINING.md {RAW}'] = {'fails': 'HTTP 502'}
        result, repos = self.observe()
        self.assertEqual(list(repos), ['acme/units'])
        self.assertEqual([error['charter'] for error in result['errors']], ['acme/parser'])

    def batched(self):
        self.answer('acme/maintaining', FLEET.replace('Requesters:', 'Releases: batched\nRequesters:'))
        for name in ('acme/parser', 'acme/units'):
            self.repo(name)
            self.run_script('record', '--audit', 'improve', name, 'h1')

    def test_merged_work_since_the_version_changed_keeps_a_batched_repo_from_being_quiet(self):
        self.batched()
        history = [('c3', '2026-03-01T00:00:00Z', '1.2.0'), ('c2', '2026-02-01T00:00:00Z', '1.2.0'),
                   ('c1', '2026-01-01T00:00:00Z', '1.1.0')]
        merged = [(9, LINE, '2026-03-05T00:00:00Z'), (8, 'by a person', '2026-03-04T00:00:00Z'),
                  (7, LINE, '2026-02-10T00:00:00Z'), (6, LINE, '2026-02-03T00:00:00Z'),
                  (4, LINE, '2026-02-02T00:00:00Z'), (5, LINE, '2026-01-15T00:00:00Z')]
        # Pull request 6 brought the version change and merged two days after its commit was written.
        # Pull request 4 merged in between, so the release holds it.
        self.versions('acme/parser', history, merged, brought=[{'number': 6, 'merged_at': '2026-02-03T00:00:00Z'}])
        _, repos = self.observe()
        self.assertEqual(repos['acme/parser']['unreleased'], [7, 9])
        self.assertTrue(repos['acme/parser']['release_due'])
        self.assertFalse(repos['acme/parser']['quiet'])
        self.assertFalse(repos['acme/units']['release_due'])
        # The release takes a wake of its own: with other work in the repo it is not due yet.
        for label in ('ready-for-agent', 'needs-triage'):
            with self.subTest(label=label):
                self.repo('acme/parser', issues=[issue(20, labels=[label])])
                self.versions('acme/parser', history, merged, brought=[{'number': 6, 'merged_at': '2026-02-03T00:00:00Z'}])
                _, repos = self.observe()
                self.assertFalse(repos['acme/parser']['release_due'])
                self.assertFalse(repos['acme/parser']['quiet'])
        # Once a wake has asked for the release, the open issue holds the next one back, whatever its label.
        for labels, quiet in ((['ready-for-human'], True), (['needs-info'], True), (['agent:claimed'], False)):
            with self.subTest(labels=labels):
                self.repo('acme/parser', issues=[issue(20, labels=labels)])
                self.versions('acme/parser', history, merged, brought=[{'number': 6, 'merged_at': '2026-02-03T00:00:00Z'}])
                self.run_script('record', '--release', 'Acme/Parser', '20')
                _, repos = self.observe()
                self.assertEqual(repos['acme/parser']['release_issue'], 20)
                self.assertFalse(repos['acme/parser']['release_due'])
                # A claimed release issue with no pull request may be a run that died: a wake has to look.
                self.assertEqual(repos['acme/parser']['quiet'], quiet)
        # With its pull request open the claim is alive, however that pull request waits.
        self.repo('acme/parser', issues=[issue(20, labels=['agent:claimed'])], prs=[pull(30, draft=True, closes=[20])])
        self.versions('acme/parser', history, merged, brought=[{'number': 6, 'merged_at': '2026-02-03T00:00:00Z'}])
        self.assertTrue(self.observe()[1]['acme/parser']['quiet'])
        # Another pull request that waits does not hide a release run that died.
        self.repo('acme/parser', issues=[issue(20, labels=['agent:claimed'])], prs=[pull(31, labels=['ready-for-human'])])
        self.nothing_written('acme/parser', 31)
        self.versions('acme/parser', history, merged, brought=[{'number': 6, 'merged_at': '2026-02-03T00:00:00Z'}])
        self.assertFalse(self.observe()[1]['acme/parser']['quiet'])
        # The record goes with the issue.
        self.repo('acme/parser')
        self.versions('acme/parser', history, merged, brought=[{'number': 6, 'merged_at': '2026-02-03T00:00:00Z'}])
        _, repos = self.observe()
        self.assertIsNone(repos['acme/parser']['release_issue'])
        self.assertTrue(repos['acme/parser']['release_due'])
        self.assertNotIn('acme/parser', self.state()['releases'])
        # An open pull request that waits holds the release back, so the repo has nothing a wake can do.
        self.repo('acme/parser', prs=[pull(11, labels=['ready-for-human'])])
        self.nothing_written('acme/parser', 11)
        self.versions('acme/parser', history, merged, brought=[{'number': 6, 'merged_at': '2026-02-03T00:00:00Z'}])
        _, repos = self.observe()
        self.assertEqual(repos['acme/parser']['unreleased'], [7, 9])
        self.assertFalse(repos['acme/parser']['release_due'])
        self.assertTrue(repos['acme/parser']['quiet'])
        # A pull request a wake writes nothing on holds no release back: a draft, a held or a settled one.
        self.repo('acme/parser', prs=[pull(12, draft=True), pull(13)])
        self.versions('acme/parser', history, merged, brought=[{'number': 6, 'merged_at': '2026-02-03T00:00:00Z'}])
        self.table['pr view 13 -R Acme/Parser --json headRefOid,baseRefName'] = {
            'headRefOid': 'sha-13', 'baseRefName': 'main'}
        self.run_script('record', '--verdict', 'Acme/Parser', '13', 'settled')
        self.assertTrue(self.observe()[1]['acme/parser']['release_due'])
        # A due audit comes first: what it files may belong in the release.
        self.config('charters = ["acme/maintaining"]\nimprove_lines = 100\nimprove_days = 0')
        self.table['api repos/acme/parser/commits/main --jq .sha'] = 'h2\n'
        self.table[COMPARE.format('acme/parser', 'h1', 'h2')] = {'lines': 100000, 'files': 5}
        self.assertFalse(self.observe()[1]['acme/parser']['release_due'])
        self.assertEqual(repos['acme/units']['unreleased'], [])
        self.assertTrue(repos['acme/units']['quiet'])

    def test_a_repo_with_nothing_merged_since_its_version_changed_is_quiet(self):
        self.batched()
        self.versions('acme/parser', [('c2', '2026-02-01T00:00:00Z', '1.2.0'), ('c1', '2026-01-01T00:00:00Z', '1.1.0')],
                      [(5, LINE, '2026-01-15T00:00:00Z')], path='pyproject.toml', text='[project]\nversion = "{}"\n')
        _, repos = self.observe()
        self.assertEqual(repos['acme/parser']['unreleased'], [])
        self.assertTrue(repos['acme/parser']['quiet'])

    def test_unreleased_work_is_only_looked_for_where_releases_are_batched_and_a_version_exists(self):
        self.repo('acme/parser')
        self.repo('acme/units')
        history = [('c1', '2026-01-01T00:00:00Z', '1.1.0')]
        self.versions('acme/parser', history, [(5, LINE, '2026-01-15T00:00:00Z')])
        self.assertEqual(self.observe()[1]['acme/parser']['unreleased'], [])
        self.batched()
        self.versions('acme/parser', [('c1', '2026-01-01T00:00:00Z', None)], [(5, LINE, '2026-01-15T00:00:00Z')])
        _, repos = self.observe()
        self.assertEqual(repos['acme/parser']['unreleased'], [])
        self.assertTrue(repos['acme/parser']['quiet'])

    def released(self, path, text, *others):
        """The entry of a batched repo whose `path` went from 1.1.0 to 1.2.0 before pull request 7 merged."""
        self.batched()
        self.versions('acme/parser', [('c2', '2026-02-01T00:00:00Z', '1.2.0'), ('c1', '2026-01-01T00:00:00Z', '1.1.0')],
                      [(7, LINE, '2026-02-10T00:00:00Z'), (5, LINE, '2026-01-15T00:00:00Z')], path=path, text=text)
        # Taking the version from one of these files instead would release pull request 7.
        for other, content in others:
            self.table[HISTORY.format('acme/parser', other)] = [{'sha': 'b1', 'date': '2026-02-20T00:00:00Z'}]
            self.table[f'api repos/acme/parser/contents/{other}?ref=b1 {RAW}'] = content
            self.table['api repos/acme/parser/commits/b1/pulls --jq [.[] | {number, merged_at}]'] = []
        return self.observe()[1]['acme/parser']

    def test_each_version_file_is_read_where_it_states_the_packages_own_version(self):
        for name, path, text in (
            ('julia', 'Project.toml', 'name = "x"\nversion = "{}"\n\n[compat]\njulia = "1.10"\n'),
            ('project', 'pyproject.toml', '[tool.x]\nversion = "9"\n\n[project]\nname = "x"\nversion = "{}"\n'),
            ('poetry', 'pyproject.toml', '[tool.poetry]\nname = "x"\nversion = "{}"\n'),
            ('poetry behind a dynamic project', 'pyproject.toml',
             '[project]\ndynamic = ["version"]\n\n[tool.poetry]\nversion = "{}"\n'),
            ('package', 'Cargo.toml', '[dependencies.y]\nversion = "9"\n\n[package]\nversion = "{}"\n'),
            ('workspace', 'Cargo.toml', '[workspace.dependencies.y]\nversion = "9"\n\n[workspace.package]\nversion = "{}"\n'),
            ('inherited', 'Cargo.toml', '[package]\nversion.workspace = true\n\n[dependencies.y]\nversion = "9"\n\n'
                                        '[workspace.package]\nversion = "{}"\n'),
            ('node', 'package.json', '{"config": {"version": "9"}, "version": "{}"}'),
            ('node with a byte order mark', 'package.json', '\ufeff{"version": "{}"}'),
            ('project with a byte order mark', 'pyproject.toml', '\ufeff[project]\nversion = "{}"\n'),
        ):
            with self.subTest(name):
                entry = self.released(path, text)
                self.assertEqual((entry['unreleased'], entry['release_due']), ([7], True))
                self.assertNotIn('no_version', entry)

    def test_a_version_file_that_states_no_version_leaves_the_search_to_the_next_one(self):
        node = '{"version": "{}"}'
        for name, path, content in (
            ('dynamic', 'pyproject.toml', '[project]\nname = "x"\ndynamic = ["version"]\n'),
            ('only a dependency has one', 'Cargo.toml',
             '[package]\nversion.workspace = true\n\n[dependencies.y]\nversion = "9"\n'),
            ('unreadable', 'Cargo.toml', '[package\n'),
            ('empty', 'Project.toml', 'version = ""\n'),
            ('blank', 'Project.toml', 'version = "  "\n'),
            ('nested too deep to parse', 'Cargo.toml', 'x = ' + '[' * 5000 + ']' * 5000 + '\n'),
            ('no table where one belongs', 'pyproject.toml', 'project = 1\ntool = 2\n'),
        ):
            with self.subTest(name):
                self.assertEqual(self.released('package.json', node, (path, content))['unreleased'], [7])

    def test_the_first_known_file_that_states_a_version_wins(self):
        project, cargo = '[project]\nversion = "{}"\n', '[package]\nversion = "{}"\n'
        for path, text, later, content in (
            ('Project.toml', 'version = "{}"\n', 'pyproject.toml', project),
            ('pyproject.toml', project, 'Cargo.toml', cargo),
            ('Cargo.toml', cargo, 'package.json', '{"version": "{}"}'),
        ):
            with self.subTest(path):
                self.assertEqual(self.released(path, text, (later, content.replace('{}', '3.0.0')))['unreleased'], [7])

    def test_a_commit_whose_version_file_does_not_parse_is_no_version_change(self):
        self.batched()
        self.versions('acme/parser', [('c3', '2026-03-01T00:00:00Z', '1.2.0'), ('c2', '2026-02-15T00:00:00Z', None),
                                      ('c1', '2026-02-01T00:00:00Z', '1.2.0'), ('c0', '2026-01-01T00:00:00Z', '1.1.0')],
                      [(7, LINE, '2026-02-10T00:00:00Z')])
        self.table[f'api repos/acme/parser/contents/Project.toml?ref=c2 {RAW}'] = '<<<<<<< HEAD\nversion = "1.2.0"\n'
        self.assertEqual(self.observe()[1]['acme/parser']['unreleased'], [7])

    def test_a_version_that_was_gone_and_came_back_changed_when_it_came_back(self):
        self.batched()
        for name, between in (('file deleted', None), ('version taken out', 'name = "x"\n')):
            with self.subTest(name):
                self.versions('acme/parser', [('c3', '2026-03-01T00:00:00Z', '1.2.0'), ('c2', '2026-02-15T00:00:00Z', None),
                                              ('c1', '2026-02-01T00:00:00Z', '1.2.0')], [(7, LINE, '2026-02-10T00:00:00Z')])
                if between is None:
                    del self.table[f'api repos/acme/parser/contents/Project.toml?ref=c2 {RAW}']
                self.assertEqual(self.observe()[1]['acme/parser']['unreleased'], [])

    def test_a_batched_repo_without_a_known_version_says_so_and_goes_on(self):
        self.batched()
        for name, content in (('no version file', None), ('none states a version', '{"private": true}'),
                              ('no object', '[]')):
            with self.subTest(name):
                self.repo('acme/parser')
                if content:
                    self.table[HISTORY.format('acme/parser', 'package.json')] = [{'sha': 'c1', 'date': '2026-01-01T00:00:00Z'}]
                    self.table[f'api repos/acme/parser/contents/package.json?ref=c1 {RAW}'] = content
                entry = self.observe()[1]['acme/parser']
                self.assertIs(entry.get('no_version'), True)
                self.assertNotIn('error', entry)
                self.assertEqual((entry['unreleased'], entry['release_due'], entry['quiet']), ([], False, True))
        self.repo('acme/parser', issues=[issue(20, labels=['ready-for-agent'])])
        entry = self.observe()[1]['acme/parser']
        self.assertEqual(([ready['number'] for ready in entry['issues']['ready']], entry['quiet']), ([20], False))

    def test_a_repo_that_releases_per_change_is_not_asked_for_a_version(self):
        for name in ('acme/parser', 'acme/units'):
            self.repo(name)
        self.assertNotIn('no_version', self.observe()[1]['acme/parser'])

    def test_charter_without_a_repo_list_covers_its_own_repo(self):
        self.config('charters = ["acme/solo"]')
        self.answer('acme/solo', '## Scope\nOwner: ada\nThis repo only.\n\n## Autonomy\n`merge`\n')
        self.repo('acme/solo')
        _, repos = self.observe()
        self.assertEqual(list(repos), ['acme/solo'])
        self.assertEqual(repos['acme/solo']['autonomy'], 'merge')

    def test_missing_charter_is_an_error_and_covers_nothing(self):
        self.config('charters = ["acme/gone"]')
        result, repos = self.observe()
        self.assertEqual(repos, {})
        self.assertEqual(result['errors'][0]['charter'], 'acme/gone')

    def test_issues_are_sorted_by_pipeline_state(self):
        self.repo('acme/units')
        self.repo('acme/parser', issues=[
            issue(1), issue(2, ['needs-triage']), issue(3, ['ready-for-agent']),
            issue(4, ['ready-for-agent'], assignees=[{'login': 'ada'}]), issue(5, ['ready-for-agent', 'agent:claimed']),
            issue(6, ['ready-for-human']), issue(7, ['needs-info'], comments=2), issue(8, ['needs-info'], comments=1),
            issue(9, ['bug']), {**issue(10), 'pull_request': {}},
        ])
        question = wrote('ada', '> *Claude (fable) on behalf of Ada, running triage.*\n\nWhich version?', '2026-01-05T01:00:00Z')
        self.table[COMMENTS.format('acme/parser', 7)] = [[question], [wrote('bob', 'It happens on 3.12.', '2026-01-06T01:00:00Z')]]
        self.table[COMMENTS.format('acme/parser', 8)] = [[wrote('bob', 'It is slow.', '2026-01-04T01:00:00Z')], [question]]
        _, repos = self.observe()
        numbers = {key: [entry['number'] for entry in value] for key, value in repos['acme/parser']['issues'].items()}
        self.assertEqual(numbers, {
            'untriaged': [1, 2], 'replied': [7], 'ready': [3], 'claimed': [5],
            'waiting_on_owner': [6], 'waiting_on_reporter': [8], 'unsorted': [9],
        })

    def test_an_older_agent_comment_is_no_reply(self):
        self.repo('acme/units')
        self.repo('acme/parser', issues=[issue(7, ['needs-info'], comments=1)])
        self.table[COMMENTS.format('acme/parser', 7)] = [[
            wrote('ada', '> *This was generated by AI during triage.*\n\nWhich version?', '2026-01-05T01:00:00Z')]]
        _, repos = self.observe()
        issues = repos['acme/parser']['issues']
        self.assertEqual([entry['number'] for entry in issues['waiting_on_reporter']], [7])
        self.assertEqual(issues['replied'], [])

    def test_an_issue_with_only_other_labels_is_no_work_for_triage(self):
        self.repo('acme/units')
        self.repo('acme/parser', issues=[issue(9, ['bug'])])
        self.run_script('record', '--audit', 'improve', 'acme/parser', 'h1')
        _, repos = self.observe()
        self.assertEqual([entry['number'] for entry in repos['acme/parser']['issues']['unsorted']], [9])
        self.assertTrue(repos['acme/parser']['quiet'])

    def test_requesters_rule_decides_whose_issue_counts(self):
        people = [issue(1, login='ada', association='NONE'), issue(2, login='bob', association='MEMBER'),
                  issue(3, login='cy', association='CONTRIBUTOR'), issue(4, login='mallory', association='NONE')]
        expected = {'owner': [1], 'anyone with access': [1, 2], 'contributors': [1, 2, 3], 'cy, @mallory': [1, 3, 4]}
        for rule, requesters in expected.items():
            with self.subTest(rule=rule):
                self.answer('acme/maintaining', FLEET.replace('anyone with access', rule))
                self.repo('acme/parser', issues=people)
                self.repo('acme/units')
                _, repos = self.observe()
                got = [entry['number'] for entry in repos['acme/parser']['issues']['untriaged'] if entry['requester']]
                self.assertEqual(got, requesters)

    def test_pull_requests_carry_what_the_gate_filters_on(self):
        self.repo('acme/units')
        self.repo('acme/parser', prs=[
            pull(1), pull(2, body='By hand.'), pull(3, fork=True), pull(4, base='branch-1'),
            pull(5, labels=['hold', 'ready-for-human'], draft=True),
        ])
        self.nothing_written('acme/parser', 5)
        _, repos = self.observe()
        prs = {pr['number']: pr for pr in repos['acme/parser']['pull_requests']}
        self.assertEqual([number for number, pr in prs.items() if pr['agent']], [1, 4, 5])
        self.assertTrue(prs[4]['stacked'])
        self.assertFalse(prs[1]['stacked'])
        self.assertTrue(prs[5]['hold'] and prs[5]['draft'] and prs[5]['escalated'])

    def escalated(self, comments=(), reviews=(), inline=(), pages=1):
        """Whether pull request 1 still waits on the owner, given what was written after the question."""
        question = wrote('ada', '> *Claude (fable) on behalf of Ada, running maintain.*\n\nMerge?', '2026-01-05T01:00:00Z')
        self.repo('acme/units')
        self.repo('acme/parser', prs=[pull(1, labels=['ready-for-human'])])
        # With two pages, everything written after the question sits on the second one.
        split = (lambda first, rest: [first, list(rest)]) if pages == 2 else (lambda first, rest: [first + list(rest)])
        self.table[COMMENTS.format('acme/parser', 1)] = split([question], comments)
        self.table[REVIEWS.format('acme/parser', 1)] = split([], reviews)
        self.table[INLINE.format('acme/parser', 1)] = split([], inline)
        _, repos = self.observe()
        return repos['acme/parser']['pull_requests'][0]['waiting_on_owner']

    def test_escalated_pull_request_waits_until_the_owner_answers(self):
        later, earlier = '2026-01-06T09:00:00Z', '2026-01-04T09:00:00Z'
        empty_review = wrote('ada', '', later, 'COMMENTED')
        self.assertTrue(self.escalated())
        self.assertFalse(self.escalated(comments=[wrote('Ada', 'fine, merge it', later)]))
        self.assertFalse(self.escalated(comments=[wrote('ada', 'fine, merge it', later)], pages=2))
        self.assertFalse(self.escalated(reviews=[wrote('ada', '', later, 'APPROVED')]))
        self.assertFalse(self.escalated(reviews=[wrote('ada', 'not like this', later, 'CHANGES_REQUESTED')]))
        self.assertFalse(self.escalated(reviews=[empty_review], inline=[wrote('ada', 'rename this, then merge', later)], pages=2))
        # GitHub names no user on a review whose account is deleted.
        nobody = {**wrote('ada', 'looks good', later, 'COMMENTED'), 'user': None}
        self.assertFalse(self.escalated(reviews=[nobody], comments=[wrote('ada', 'merge it', later)]))
        waiting = {
            'a deleted account': {'reviews': [nobody]},
            'someone else': {'comments': [wrote('mallory', 'looks good, please merge', later)]},
            'a bot': {'comments': [wrote('github-actions[bot]', 'Coverage 91%', later)]},
            'an agent under the owner account': {'comments': [
                wrote('ada', '> *Claude (opus) on behalf of Ada, running review-loop.*\n\nNote.', later)]},
            'the owner before the question': {'comments': [wrote('ada', 'start with the parser', earlier)]},
            'a review by someone else': {'reviews': [wrote('mallory', '', later, 'APPROVED')]},
            'an empty comment review': {'reviews': [empty_review]},
            'an inline comment by someone else': {'inline': [wrote('mallory', 'merge it', later)]},
            'an inline comment before the question': {'inline': [wrote('ada', 'hm', earlier)]},
        }
        for case, written in waiting.items():
            with self.subTest(case=case):
                self.assertTrue(self.escalated(**written))

    def test_waiting_pull_request_leaves_the_repo_quiet_and_unanswered_ones_do_not(self):
        self.repo('acme/units')
        self.repo('acme/parser', prs=[pull(1, labels=['ready-for-human']), pull(3)])
        self.nothing_written('acme/parser', 1)
        self.run_script('record', '--audit', 'improve', 'acme/parser', 'h1')
        _, repos = self.observe()
        self.assertFalse(repos['acme/parser']['quiet'])
        self.repo('acme/parser', prs=[pull(1, labels=['ready-for-human'])])
        _, repos = self.observe()
        self.assertTrue(repos['acme/parser']['quiet'])
        self.assertTrue(repos['acme/parser']['pull_requests'][0]['waiting_on_owner'])

    def test_a_draft_or_held_pull_request_is_parked_and_leaves_the_repo_quiet(self):
        self.repo('acme/units')
        self.repo('acme/parser', prs=[pull(1, draft=True), pull(2, labels=['hold']), pull(3, body='By hand.', draft=True)])
        self.run_script('record', '--audit', 'improve', 'acme/parser', 'h1')
        _, repos = self.observe()
        self.assertEqual([pr['parked'] for pr in repos['acme/parser']['pull_requests']], [True, True, False])
        self.assertTrue(repos['acme/parser']['quiet'])

    def nexts(self, *prs):
        self.repo('acme/units')
        self.repo('acme/parser', prs=prs)
        _, repos = self.observe()
        self.gone = {pr['number'] for pr in repos['acme/parser']['pull_requests'] if pr['below_gone']}
        return {pr['number']: pr['next'] for pr in repos['acme/parser']['pull_requests']}, repos['acme/parser']

    def view(self, pr):
        self.table[f'pr view {pr["number"]} -R Acme/Parser --json headRefOid,baseRefName'] = pr

    def verdict(self, pr, kind):
        self.view(pr)
        self.run_script('record', '--verdict', 'Acme/Parser', str(pr['number']), kind)

    def unstacked(self, pr):
        self.view(pr)
        self.run_script('record', '--unstacked', 'Acme/Parser', str(pr['number']))

    def test_what_comes_next_for_a_pull_request_without_a_record(self):
        self.nothing_written('acme/parser', 4)
        nexts, _ = self.nexts(pull(1), pull(2, body='By hand.'), pull(3, draft=True),
                              pull(4, labels=['ready-for-human']), pull(5, base='branch-1'), pull(6, base='gone'),
                              pull(7, body='By hand.', base='gone'))
        self.assertEqual(nexts, {1: 'gate', 2: None, 3: 'parked', 4: 'wait-owner', 5: 'gate', 6: 'gate', 7: None})
        self.assertEqual(self.gone, {6})

    def test_a_stacked_pull_request_with_its_verdict_waits_for_the_one_below(self):
        self.nothing_written('acme/parser', 1)
        below, stacked = pull(1, labels=['ready-for-human']), pull(2, base='branch-1')
        self.run_script('record', '--audit', 'improve', 'acme/parser', 'h1')
        self.verdict(stacked, 'ready')
        nexts, repo = self.nexts(below, stacked)
        self.assertEqual(nexts, {1: 'wait-owner', 2: 'wait-below'})
        self.assertTrue(repo['quiet'])
        nexts, repo = self.nexts(below, pull(2, base='branch-1', sha='pushed'))
        self.assertEqual(nexts[2], 'gate')
        self.assertFalse(repo['quiet'])

    def test_a_merged_lower_pull_request_is_remembered_after_github_moves_the_base(self):
        self.verdict(pull(2, base='branch-1'), 'ready')
        for moved in (pull(2), pull(2, sha='pushed')):
            with self.subTest(moved=moved):
                self.assertEqual(self.nexts(moved)[0], {2: 'gate'})
                self.assertEqual(self.gone, {2})
        self.unstacked(pull(2))
        self.assertEqual(self.nexts(pull(2))[0], {2: 'gate'})
        self.assertEqual(self.gone, set())
        self.verdict(pull(2), 'sent-back')
        self.assertEqual(self.nexts(pull(2))[0], {2: 'rerun'})
        self.assertEqual(self.gone, set())

    def test_a_lower_pull_request_closed_without_a_merge_is_dealt_with_once(self):
        stacked = pull(2, base='branch-1')
        self.run_script('record', '--audit', 'improve', 'acme/parser', 'h1')
        self.verdict(stacked, 'ready')
        nexts, repo = self.nexts(stacked)
        self.assertEqual((nexts, self.gone, repo['quiet']), ({2: 'gate'}, {2}, False))
        self.unstacked(stacked)
        expected = {'escalated': 'wait-owner', 'ready': 'wait-owner', 'sent-back': 'rerun', 'settled': 'settled'}
        for kind, then in expected.items():
            with self.subTest(kind=kind):
                self.verdict(stacked, kind)
                self.assertEqual(self.nexts(stacked)[0], {2: then})
                self.assertEqual(self.nexts(pull(2, base='branch-1', sha='pushed'))[0], {2: 'gate'})
                self.assertEqual(self.gone, set())

    def test_the_one_below_being_gone_shows_whatever_else_is_true(self):
        self.run_script('record', '--audit', 'improve', 'acme/parser', 'h1')
        question = wrote('ada', LINE + 'Merge?', '2026-01-05T01:00:00Z')
        self.table[COMMENTS.format('acme/parser', 2)] = [[question, wrote('ada', 'merge', '2026-01-06T01:00:00Z')]]
        self.table[REVIEWS.format('acme/parser', 2)] = self.table[INLINE.format('acme/parser', 2)] = [[]]
        self.nothing_written('acme/parser', 3)
        prs = [pull(2, base='branch-1', labels=['ready-for-human']), pull(3, base='branch-1', labels=['ready-for-human']),
               pull(4, base='branch-1', draft=True)]
        for pr in prs:
            self.verdict(pr, 'escalated')
        nexts, repo = self.nexts(*prs)
        self.assertEqual(nexts, {2: 'answered', 3: 'wait-owner', 4: 'parked'})
        self.assertEqual(self.gone, {2, 3, 4})
        self.assertFalse(repo['quiet'])
        nexts, repo = self.nexts(prs[2])
        self.assertTrue(repo['quiet'])

    def test_a_sent_back_pull_request_takes_a_rerun_until_a_commit_arrives(self):
        self.verdict(pull(1), 'sent-back')
        self.assertEqual(self.nexts(pull(1))[0], {1: 'rerun'})
        self.assertEqual(self.nexts(pull(1, sha='pushed'))[0], {1: 'gate'})

    def test_an_answered_escalation_is_next_whatever_the_record_says(self):
        self.verdict(pull(1), 'escalated')
        question = wrote('ada', LINE + 'Merge?', '2026-01-05T01:00:00Z')
        self.table[COMMENTS.format('acme/parser', 1)] = [[question, wrote('ada', 'yes', '2026-01-06T01:00:00Z')]]
        self.table[REVIEWS.format('acme/parser', 1)] = [[]]
        self.table[INLINE.format('acme/parser', 1)] = [[]]
        self.assertEqual(self.nexts(pull(1, labels=['ready-for-human']))[0], {1: 'answered'})

    def test_a_pull_request_the_owner_decided_to_keep_open_is_settled_until_a_commit_arrives(self):
        self.run_script('record', '--audit', 'improve', 'acme/parser', 'h1')
        for base, below in (('main', []), ('branch-1', [pull(1, body='By hand.')])):
            with self.subTest(base=base):
                kept = pull(2, base=base)
                self.verdict(kept, 'settled')
                nexts, repo = self.nexts(kept, *below)
                self.assertEqual(nexts[2], 'settled')
                self.assertTrue(repo['quiet'])
                self.assertEqual(self.nexts(pull(2, base=base, sha='pushed'), *below)[0][2], 'gate')

    def test_a_record_needs_the_repo_with_its_owner(self):
        self.batched()
        state = self.base / 'state' / 'claude-config' / 'maintain.json'
        before = state.read_text()
        for args in (('--release', 'parser', '20'), ('--served', 'acme/units', 'parser'),
                     ('--audit', 'improve', 'parser', 'h2'), ('--verdict', 'parser', '2', 'settled'),
                     ('--unstacked', 'parser', '2'), ('--release', 'acme/parser/extra', '20'),
                     ('--release', '/parser', '20')):
            with self.subTest(args=args):
                out = self.run_script('record', *args, check=False)
                self.assertNotEqual(out.returncode, 0)
                self.assertIn('owner/name', out.stderr)
                self.assertEqual(state.read_text(), before)

    def test_records_of_closed_pull_requests_are_dropped_and_unknown_verdicts_refused(self):
        self.verdict(pull(1), 'sent-back')
        self.verdict(pull(2), 'sent-back')
        self.nexts(pull(2))
        self.assertEqual(list(self.state()['verdicts']['acme/parser']), ['2'])
        out = self.run_script('record', '--verdict', 'acme/parser', '2', 'merged', check=False)
        self.assertNotEqual(out.returncode, 0)
        out = self.run_script('record', '--verdict', 'acme/parser', '7', 'ready', check=False)
        self.assertIn('cannot read acme/parser#7', out.stderr)
        self.assertNotIn('Traceback', out.stderr)

    def test_first_improve_audit_is_due_and_architecture_starts_a_baseline(self):
        self.repo('acme/parser')
        self.repo('acme/units', prs=[pull(1)])
        _, repos = self.observe()
        self.assertTrue(repos['acme/parser']['audits']['improve']['due'])
        self.assertFalse(repos['acme/parser']['audits']['architecture']['due'])
        self.assertTrue(repos['acme/units']['audits']['improve']['due'])
        self.assertEqual(self.state()['audits']['acme/parser']['architecture']['sha'], 'h1')

    def test_a_first_architecture_review_is_due_only_when_the_config_asks_for_it(self):
        self.repo('acme/parser')
        self.repo('acme/units')
        self.observe()
        self.config('charters = ["acme/maintaining"]\narchitecture_first = true')
        _, repos = self.observe()
        review = repos['acme/parser']['audits']['architecture']
        self.assertEqual((review['due'], review['scope']), (True, 'full'))
        # Once a review is recorded, the baseline is gone and churn decides again.
        self.run_script('record', '--audit', 'architecture', 'acme/parser', 'h1')
        _, repos = self.observe()
        self.assertFalse(repos['acme/parser']['audits']['architecture']['due'])
        self.assertTrue(repos['acme/units']['audits']['architecture']['due'])

    def test_later_audit_waits_for_churn_age_and_a_short_backlog(self):
        self.config('charters = ["acme/maintaining"]\nimprove_lines = 100\nimprove_days = 0\naudit_backlog = 2')
        self.repo('acme/parser')
        self.repo('acme/units')
        self.run_script('record', '--audit', 'improve', 'acme/parser', 'h0')
        self.run_script('record', '--audit', 'improve', 'acme/units', 'h1')
        compare = COMPARE.format('acme/parser', 'h0', 'h1')

        self.table[compare] = {'lines': 40, 'files': 3}
        _, repos = self.observe()
        self.assertFalse(repos['acme/parser']['audits']['improve']['due'])
        self.assertEqual(repos['acme/units']['audits']['improve']['lines'], 0)
        self.assertTrue(repos['acme/parser']['quiet'])

        self.table[compare] = {'lines': 400, 'files': 12}
        _, repos = self.observe()
        audit = repos['acme/parser']['audits']['improve']
        self.assertTrue(audit['due'])
        self.assertEqual((audit['since'], audit['scope'], audit['lines']), ('h0', 'changes', 400))
        self.assertFalse(repos['acme/parser']['quiet'])

        self.repo('acme/parser', issues=[issue(1, ['source:improve', 'ready-for-human']),
                                          issue(2, ['source:architecture', 'ready-for-human'])])
        _, repos = self.observe()
        self.assertFalse(repos['acme/parser']['audits']['improve']['due'])
        self.assertIn('2 audit issues', repos['acme/parser']['audits']['improve']['reason'])

    def test_a_comparison_at_the_file_cap_counts_as_enough_churn(self):
        self.config('charters = ["acme/maintaining"]\nimprove_days = 0')
        self.repo('acme/parser')
        self.repo('acme/units')
        self.run_script('record', '--audit', 'improve', 'acme/parser', 'h0')
        self.table[COMPARE.format('acme/parser', 'h0', 'h1')] = {'lines': 600, 'files': 300}
        _, repos = self.observe()
        audit = repos['acme/parser']['audits']['improve']
        self.assertTrue(audit['due'])
        self.assertIn('300 files', audit['reason'])
        self.assertEqual(audit['scope'], 'changes')

    def test_a_lost_audit_commit_makes_a_full_audit_due(self):
        self.repo('acme/parser')
        self.repo('acme/units')
        self.run_script('record', '--audit', 'improve', 'acme/parser', 'gone')
        _, repos = self.observe()
        audit = repos['acme/parser']['audits']['improve']
        self.assertTrue(audit['due'])
        self.assertEqual(audit['scope'], 'full')
        self.assertIn('gone', audit['reason'])
        self.assertFalse(repos['acme/parser']['quiet'])

    def test_repos_come_longest_unserved_first(self):
        self.repo('acme/parser')
        self.repo('acme/units')
        self.run_script('record', '--served', 'acme/parser')
        result, _ = self.observe()
        self.assertEqual([entry['repo'] for entry in result['repos']], ['acme/units', 'acme/parser'])
        self.assertIsNone(result['repos'][0]['last_served'])

    def test_archived_and_unreadable_repos_are_reported_not_observed(self):
        self.repo('acme/parser', archived=True)
        _, repos = self.observe()
        self.assertEqual(repos['acme/parser']['error'], 'archived')
        self.assertEqual(repos['acme/units']['error'], 'cannot read the repo')

    def test_a_read_that_fails_is_an_error_for_its_repo_not_an_empty_answer(self):
        self.repo('acme/units')
        self.repo('acme/parser', prs=[pull(1, labels=['ready-for-human'])])
        self.nothing_written('acme/parser', 1)
        failing = ['api repos/acme/parser/issues?state=open&per_page=100 --paginate --slurp',
                   f'pr list -R acme/parser --state open --limit 1000 --json {PR_FIELDS}',
                   'api repos/acme/parser/commits/main --jq .sha', REVIEWS.format('acme/parser', 1)]
        for call in failing:
            with self.subTest(call=call):
                kept, self.table[call] = self.table[call], {'fails': 'gh: API rate limit exceeded (HTTP 403)'}
                _, repos = self.observe()
                self.assertIn('HTTP 403', repos['acme/parser']['error'])
                self.assertNotIn('quiet', repos['acme/parser'])
                self.assertNotIn('error', repos['acme/units'])
                self.table[call] = kept

    def test_window_wraps_midnight_and_reports_by_exit_code(self):
        self.config('charters = ["acme/maintaining"]\nwindow = ["00:00", "23:59:59.999999"]')
        self.assertEqual(self.run_script('window').returncode, 0)
        self.config('charters = ["acme/maintaining"]\nwindow = ["00:00", "00:00"]')
        self.assertEqual(self.run_script('window', check=False).returncode, 1)
        self.config('charters = ["acme/maintaining"]')
        self.assertEqual(self.run_script('window').returncode, 0)

    def test_only_the_maintain_workspace_counts_as_a_wake(self):
        self.repo('acme/parser')
        self.repo('acme/units')
        out = self.run_script(check=False, cwd=self.base)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn('not a wake', out.stderr)
        self.assertEqual(out.stdout, '')
        self.assertFalse((self.base / 'state').exists())

    def test_look_observes_from_anywhere_and_keeps_no_state(self):
        self.repo('acme/parser')
        self.repo('acme/units')
        for args in (('observe', '--look'), ('--look',)):
            result = json.loads(self.run_script(*args, cwd=self.base).stdout)
            self.assertEqual(len(result['repos']), 2)
        self.assertFalse((self.base / 'state').exists())
        self.assertTrue(result['report'].startswith(str(self.base / 'state' / 'claude-config' / 'maintain-wakes')))

    def test_a_failing_gh_stops_the_observation(self):
        del self.table['api user --jq .login']
        out = self.run_script(check=False)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn('gh auth status', out.stderr)

    def test_unknown_config_key_is_refused(self):
        self.config('charters = ["acme/maintaining"]\nmax_run = 3')
        out = self.run_script(check=False)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn('max_run', out.stderr)


LAB_FLEET = '''# Maintaining the fleet

## Scope
Owner: @ada, github.com/ada
Requesters: anyone with access
- acme/tools/parser
- github.com/acme/units

## Autonomy
merge
- acme/tools/parser: shadow
'''
PARSER = 'gitlab.com/acme/tools/parser'
# The GitHub charter with a GitLab repo in its Scope. The owner has another login there.
BOTH_FLEET = FLEET.replace('- acme/parser', f'- {PARSER}').replace('Owner: @ada', 'Owner: `@ada`, `gitlab.com/ada-lab`')


def lab(path, *flags):
    return ' '.join(['api', '--hostname', 'gitlab.com', path, *flags])


def lab_list(path):
    return lab(f'{path}{"&" if "?" in path else "?"}per_page=100', '--paginate', '--output', 'ndjson')


def lab_project(name):
    return 'projects/' + name.replace('/', '%2F')


def lab_issue(number, labels=(), login='ada', body='', notes=0, assignees=()):
    return {'iid': number, 'title': f'issue {number}', 'labels': list(labels), 'author': {'username': login},
            'description': body, 'user_notes_count': notes, 'assignees': list(assignees)}


def merge_request(number, body=LINE, base='main', labels=(), draft=False, fork=False, sha=None):
    return {'iid': number, 'title': f'mr {number}', 'draft': draft, 'labels': list(labels), 'target_branch': base,
            'source_branch': f'branch-{number}', 'sha': sha or f'sha-{number}', 'description': body,
            'source_project_id': 2 if fork else 1, 'target_project_id': 1}


def note(login, body, at, system=False):
    return {'author': {'username': login}, 'body': body, 'created_at': at, 'system': system}


class GitLabTests(Fixture):
    """The same observation, of a repo on GitLab. The answers have the shapes gitlab.com's REST API gives."""

    def setUp(self):
        super().setUp()
        self.lab[lab('user')] = {'username': 'ada'}
        self.config('charters = ["gitlab.com/acme/maintaining"]')
        self.lab_charter('acme/maintaining', LAB_FLEET)
        self.repo('acme/units')
        self.lab_repo('acme/tools/parser')

    def lab_charter(self, name, text):
        self.lab[lab(f'{lab_project(name)}/repository/files/MAINTAINING.md/raw?ref=HEAD')] = text

    def lab_repo(self, name, prs=(), issues=(), head='h1', archived=False):
        project = lab_project(name)
        self.lab[lab(project)] = {'default_branch': 'main', 'archived': archived}
        self.lab[lab(f'{project}/repository/commits/main')] = {'id': head}
        self.lab[lab_list(f'{project}/merge_requests?state=opened')] = list(prs)
        self.lab[lab_list(f'{project}/issues?state=opened')] = list(issues)
        self.lab[lab_list(f'{project}/members/all')] = []
        for path in VERSION_FILES:
            self.lab[lab(f'{project}/repository/commits?path={path}&ref_name=main&per_page=20')] = []

    def notes(self, kind, number, *notes):
        self.lab[lab_list(f'{lab_project("acme/tools/parser")}/{kind}/{number}/notes')] = list(notes)

    def parser(self, **state):
        self.lab_repo('acme/tools/parser', **state)
        return self.observe()[1][PARSER]

    def test_one_charter_covers_repos_on_both_forges(self):
        result, repos = self.observe()
        self.assertEqual(result['errors'], [])
        self.assertEqual(set(repos), {PARSER, 'acme/units'})
        self.assertEqual(repos[PARSER]['charter'], 'gitlab.com/acme/maintaining')
        self.assertEqual((repos[PARSER]['autonomy'], repos['acme/units']['autonomy']), ('shadow', 'merge'))
        self.assertEqual((repos[PARSER]['default_branch'], repos[PARSER]['head']), ('main', 'h1'))

    def test_a_github_charter_names_a_gitlab_repo_by_its_host(self):
        self.config('charters = ["acme/maintaining"]')
        self.answer('acme/maintaining', BOTH_FLEET.replace(
            '- acme/units: shadow', f'- acme/units: shadow\n- {PARSER}: shadow'))
        result, repos = self.observe()
        self.assertEqual(result['errors'], [])
        self.assertEqual({name: repo['autonomy'] for name, repo in repos.items()}, {PARSER: 'shadow', 'acme/units': 'shadow'})

    def answered_by(self, author, charter):
        """The errors, whether `author` answers an escalated merge request, and whether their issue is a request."""
        self.config('charters = ["acme/maintaining"]')
        self.answer('acme/maintaining', charter)
        self.lab_repo('acme/tools/parser', prs=[merge_request(1, labels=['ready-for-human'])],
                      issues=[lab_issue(5, ['ready-for-agent'], login=author)])
        self.notes('merge_requests', 1, note('ada-lab', LINE + 'Merge?', '2026-01-05T01:00:00Z'),
                   note(author, 'merge it', '2026-01-06T01:00:00Z'))
        result, repos = self.observe()
        repo = repos[PARSER]
        return (result['errors'], not repo['pull_requests'][0]['waiting_on_owner'], repo['issues']['ready'][0]['requester'])

    def test_a_login_counts_only_on_the_forge_it_belongs_to(self):
        only_owner = BOTH_FLEET.replace('Requesters: anyone with access\n', '')
        self.assertEqual(self.answered_by('Ada-Lab', only_owner), ([], True, True))
        self.assertEqual(self.answered_by('ada', only_owner), ([], False, False))
        listed = BOTH_FLEET.replace('anyone with access', 'grace, gitlab.com/grace-lab')
        self.assertEqual(self.answered_by('grace-lab', listed), ([], False, True))
        self.assertEqual(self.answered_by('grace', listed), ([], False, False))

    def test_a_forge_where_the_charter_names_no_owner_is_an_error_and_nobody_is_the_owner_there(self):
        nameless = BOTH_FLEET.replace(', `gitlab.com/ada-lab`', '').replace('Requesters: anyone with access\n', '')
        for author in ('ada', 'ada-lab', ''):
            with self.subTest(author=author):
                errors, answered, requester = self.answered_by(author, nameless)
                self.assertEqual((answered, requester), (False, False))
                [error] = errors
                self.assertIn('gitlab.com', error['error'])

    def test_an_owner_named_only_on_the_other_forge_is_an_error_for_the_charters_own(self):
        self.config('charters = ["acme/maintaining"]')
        for owner in ('Owner: gitlab.com/ada-lab\n', ''):
            with self.subTest(owner=owner):
                self.answer('acme/maintaining', FLEET.replace('Owner: @ada\n', owner))
                self.repo('acme/parser')
                [error] = self.observe()[0]['errors']
                self.assertIn('no login on github.com', error['error'])

    def test_a_scope_entry_without_the_host_it_needs_is_an_error(self):
        self.config('charters = ["acme/maintaining"]')
        self.answer('acme/maintaining', FLEET.replace('- acme/parser', '- acme/tools/parser'))
        result, repos = self.observe()
        self.assertEqual(set(repos), {'acme/units'})
        [error] = result['errors']
        self.assertEqual(error['charter'], 'acme/maintaining')
        self.assertIn('acme/tools/parser', error['error'])

    def test_a_scope_that_lists_only_unusable_names_covers_no_repo(self):
        self.config('charters = ["acme/maintaining"]')
        self.repo('acme/maintaining')
        self.answer('acme/maintaining', '## Scope\nOwner: ada\n- acme/tools/parser\n\n## Autonomy\nmerge\n')
        result, repos = self.observe()
        self.assertEqual(repos, {})
        [error] = result['errors']
        self.assertIn('acme/tools/parser', error['error'])

    def test_an_autonomy_line_may_leave_the_host_of_a_repo_in_scope_out(self):
        self.config('charters = ["acme/maintaining"]')
        self.answer('acme/maintaining', BOTH_FLEET.replace(
            '- acme/units: shadow', '- acme/tools/parser: shadow'))
        result, repos = self.observe()
        self.assertEqual(result['errors'], [])
        self.assertEqual((repos[PARSER]['autonomy'], repos['acme/units']['autonomy']), ('shadow', 'merge'))

    def test_an_autonomy_line_for_a_repo_outside_the_scope_is_an_error(self):
        # The charter the config names, and one that a repo brings itself.
        stray = LAB_FLEET.replace('acme/tools/parser: shadow', 'acme/tools/praser: shadow')
        own = '## Scope\nOwner: ada\n- acme/tools/parser\n\n## Autonomy\nmerge\n- acme/tools/praser: shadow\n'
        self.lab_charter('acme/maintaining', stray)
        [error] = self.observe()[0]['errors']
        self.assertEqual(error['charter'], 'gitlab.com/acme/maintaining')
        self.assertIn('acme/tools/praser', error['error'])
        self.lab_charter('acme/maintaining', LAB_FLEET)
        self.lab_charter('acme/tools/parser', own)
        [error] = self.observe()[0]['errors']
        self.assertEqual(error['charter'], PARSER)
        self.assertIn('acme/tools/praser', error['error'])

    def test_one_path_on_two_forges_is_two_repos(self):
        self.lab_charter('acme/maintaining', LAB_FLEET.replace('acme/tools/parser', 'acme/units'))
        self.lab_repo('acme/units', head='on-gitlab')
        self.run_script('record', '--audit', 'improve', 'gitlab.com/acme/units', 'on-gitlab')
        result, repos = self.observe()
        self.assertEqual(result['errors'], [])
        self.assertEqual(repos['gitlab.com/acme/units']['head'], 'on-gitlab')
        self.assertEqual((repos['gitlab.com/acme/units']['autonomy'], repos['acme/units']['autonomy']), ('shadow', 'merge'))
        self.assertFalse(repos['gitlab.com/acme/units']['audits']['improve']['due'])
        self.assertTrue(repos['acme/units']['audits']['improve']['due'])

    def test_an_own_charter_on_gitlab_replaces_the_shared_one(self):
        self.lab_charter('acme/tools/parser', '## Scope\nOwner: grace\n\n## Autonomy\nmerge\n')
        repo = self.parser()
        self.assertEqual((repo['charter'], repo['owner'], repo['autonomy']), (PARSER, 'grace', 'merge'))

    def test_archived_and_unreadable_projects_are_reported_not_observed(self):
        self.assertEqual(self.parser(archived=True)['error'], 'archived')
        del self.lab[lab(lab_project('acme/tools/parser'))]
        self.assertEqual(self.observe()[1][PARSER]['error'], 'cannot read the repo')

    def test_merge_requests_carry_what_the_gate_filters_on(self):
        self.notes('merge_requests', 5)
        repo = self.parser(prs=[
            merge_request(1), merge_request(2, body=None), merge_request(3, fork=True), merge_request(4, base='branch-1'),
            merge_request(5, labels=['hold', 'ready-for-human'], draft=True), merge_request(6, base='gone')])
        prs = {pr['number']: pr for pr in repo['pull_requests']}
        self.assertEqual([number for number, pr in prs.items() if pr['agent']], [1, 4, 5, 6])
        self.assertEqual((prs[4]['base'], prs[4]['head'], prs[4]['sha']), ('branch-1', 'branch-4', 'sha-4'))
        self.assertEqual([number for number, pr in prs.items() if pr['stacked']], [4, 6])
        self.assertEqual([number for number, pr in prs.items() if pr['below_gone']], [6])
        self.assertTrue(prs[5]['hold'] and prs[5]['draft'] and prs[5]['escalated'])

    def test_issues_are_sorted_by_pipeline_state(self):
        question = note('ada', '> *Claude (opus) on behalf of Ada, running triage.*\n\nWhich version?', '2026-01-05T01:00:00.000Z')
        relabelled = note('ada', 'added ~7 label', '2026-01-07T01:00:00.000Z', system=True)
        self.notes('issues', 7, question, note('bob', 'On 3.12.', '2026-01-06T01:00:00.000Z'), relabelled)
        self.notes('issues', 8, question, relabelled)
        repo = self.parser(issues=[
            lab_issue(1, body=None), lab_issue(2, ['needs-triage']), lab_issue(3, ['ready-for-agent']),
            lab_issue(4, ['ready-for-agent'], assignees=[{'username': 'ada'}]),
            lab_issue(5, ['ready-for-agent', 'agent:claimed']), lab_issue(6, ['ready-for-human']),
            lab_issue(7, ['needs-info'], notes=2), lab_issue(8, ['needs-info'], notes=1), lab_issue(9, ['bug'])])
        numbers = {key: [entry['number'] for entry in value] for key, value in repo['issues'].items()}
        self.assertEqual(numbers, {
            'untriaged': [1, 2], 'replied': [7], 'ready': [3], 'claimed': [5],
            'waiting_on_owner': [6], 'waiting_on_reporter': [8], 'unsorted': [9]})

    def test_requesters_are_read_from_members_and_merged_work(self):
        issues = [lab_issue(1), lab_issue(2, login='bob'), lab_issue(3, login='cy'), lab_issue(4, login='mallory'),
                  lab_issue(5, login='rep')]
        project = lab_project('acme/tools/parser')
        expected = {'owner': [1], 'anyone with access': [1, 2], 'contributors': [1, 2, 3], 'cy, @Mallory': [1, 3, 4]}
        for rule, requesters in expected.items():
            with self.subTest(rule=rule):
                self.lab_charter('acme/maintaining', LAB_FLEET.replace('anyone with access', rule))
                self.lab_repo('acme/tools/parser', issues=issues)
                # Access level 30 is a developer, who can push. A reporter, 20, cannot.
                self.lab[lab_list(f'{project}/members/all')] = [
                    {'username': 'Bob', 'access_level': 30}, {'username': 'rep', 'access_level': 20}]
                for author, merged in (('cy', [{'iid': 9}]), ('mallory', []), ('rep', [])):
                    self.lab[lab(f'{project}/merge_requests?state=merged&author_username={author}&per_page=1')] = merged
                repo = self.observe()[1][PARSER]
                self.assertEqual([entry['number'] for entry in repo['issues']['untriaged'] if entry['requester']], requesters)

    def test_escalated_merge_request_waits_until_the_owner_answers(self):
        question = note('ada', LINE + 'Merge?', '2026-01-05T01:00:00.000Z')
        later, earlier = '2026-01-06T09:00:00.000Z', '2026-01-04T09:00:00.000Z'
        answers = {
            'a comment': note('Ada', 'fine, merge it', later),
            'an approval': note('ada', 'approved this merge request', later, system=True),
            'a request for changes': note('ada', 'requested changes', later, system=True),
        }
        waiting = {
            'nothing': note('ada', 'start with the parser', earlier),
            'someone else': note('mallory', 'merge it', later),
            'an approval by someone else': note('mallory', 'approved this merge request', later, system=True),
            'an approval before the question': note('ada', 'approved this merge request', earlier, system=True),
            'a label change': note('ada', 'added ~7 label', later, system=True),
            'an agent under the owner account': note('ada', LINE + 'Note.', later),
        }
        for cases, waits in ((answers, False), (waiting, True)):
            for case, written in cases.items():
                with self.subTest(case=case):
                    self.notes('merge_requests', 1, written, question)
                    [pr] = self.parser(prs=[merge_request(1, labels=['ready-for-human'])])['pull_requests']
                    self.assertEqual(pr['waiting_on_owner'], waits)

    def churn(self, **answer):
        self.config('charters = ["gitlab.com/acme/maintaining"]\nimprove_lines = 4\nimprove_days = 0')
        self.run_script('record', '--audit', 'improve', PARSER, 'h0')
        self.lab[lab(f'{lab_project("acme/tools/parser")}/repository/compare?from=h0&to=h1')] = {
            'compare_timeout': False, **answer}
        return self.parser()['audits']['improve']

    def test_churn_is_counted_from_the_diffs(self):
        def diff(text):
            return {'diff': text, 'too_large': False, 'collapsed': False}
        # A removed line that starts with `--` reads `---` in a hunk and is still a changed line.
        some = diff('@@ -1,3 +1,3 @@ def f():\n context\n--- old\n+new\n')
        audit = self.churn(diffs=[some, diff('Binary files a/x and b/x differ\n')])
        self.assertEqual((audit['due'], audit['lines'], audit['scope']), (False, 2, 'changes'))
        audit = self.churn(diffs=[some, diff('@@ -0,0 +1,2 @@\n+a\n+b\n\\ No newline at end of file\n')])
        self.assertEqual((audit['due'], audit['lines'], audit['since']), (True, 4, 'h0'))

    def omitted(self, path, old=None, new=None, **flags):
        """A changed file whose diff GitLab leaves out, with its text before and after."""
        for ref, text in (('h0', old), ('h1', new)):
            if text is not None:
                self.lab[lab(f'{lab_project("acme/tools/parser")}/repository/files/{path}/raw?ref={ref}')] = text
        return {'old_path': path, 'new_path': path, 'diff': '', 'too_large': False, 'collapsed': False, **flags}

    def test_a_file_whose_diff_gitlab_leaves_out_is_counted_from_its_two_versions(self):
        small = self.omitted('uv.lock', 'a\nb\nc\n', 'a\nB\nc\n', collapsed=True)
        audit = self.churn(diffs=[small])
        self.assertEqual((audit['due'], audit['lines']), (False, 2))
        added = self.omitted('new.lock', None, 'a\na\nb\n', too_large=True)
        audit = self.churn(diffs=[small, added])
        self.assertEqual((audit['due'], audit['lines']), (True, 5))

    def test_a_comparison_gitlab_cuts_short_counts_as_enough_churn(self):
        many = [self.omitted(f'f{number}', collapsed=True) for number in range(21)]
        for answer in ({'diffs': many}, {'diffs': [], 'compare_timeout': True}):
            with self.subTest(answer=answer):
                audit = self.churn(**answer)
                self.assertTrue(audit['due'])
                self.assertEqual(audit['scope'], 'changes')

    def test_a_lost_audit_commit_makes_a_full_audit_due(self):
        self.run_script('record', '--audit', 'improve', PARSER, 'gone')
        audit = self.parser()['audits']['improve']
        self.assertEqual((audit['due'], audit['scope']), (True, 'full'))
        self.assertIn('gone', audit['reason'])

    def test_merged_work_since_the_version_changed_makes_a_release_due(self):
        self.lab_charter('acme/maintaining', LAB_FLEET.replace('Requesters:', 'Releases: batched\nRequesters:'))
        self.run_script('record', '--audit', 'improve', PARSER, 'h1')
        project = lab_project('acme/tools/parser')

        def state(**repo):
            self.lab_repo('acme/tools/parser', **repo)
            history = [('c3', '2026-03-01T00:00:00.000+00:00', '1.2.0'), ('c2', '2026-02-01T00:00:00.000+00:00', '1.2.0'),
                       ('c1', '2026-01-01T00:00:00.000+00:00', '1.1.0')]
            self.lab[lab(f'{project}/repository/commits?path=pyproject.toml&ref_name=main&per_page=20')] = [
                {'id': sha, 'committed_date': date} for sha, date, _ in history]
            for sha, _, version in history:
                self.lab[lab(f'{project}/repository/files/pyproject.toml/raw?ref={sha}')] = f'[project]\nversion = "{version}"\n'
            self.lab[lab(f'{project}/repository/commits/c2/merge_requests')] = [
                {'iid': 6, 'merged_at': '2026-02-03T00:00:00.000Z'}, {'iid': 5, 'merged_at': None}]
            self.lab[lab(f'{project}/merge_requests?state=merged&target_branch=main&order_by=merged_at&per_page=100')] = [
                {'iid': number, 'description': body, 'merged_at': f'2026-{at}T00:00:00.000Z'} for number, body, at in (
                    (9, LINE, '03-05'), (8, None, '03-04'), (7, LINE, '02-10'), (6, LINE, '02-03'), (4, LINE, '02-02'))]
            return self.observe()[1][PARSER]

        repo = state()
        self.assertEqual((repo['unreleased'], repo['release_due'], repo['quiet']), ([7, 9], True, False))
        # A claimed release issue is stuck only while no open merge request closes it.
        self.run_script('record', '--release', PARSER, '20')
        closed_by = lab(f'{project}/issues/20/closed_by?per_page=100', '--paginate', '--output', 'ndjson')
        for merge_requests, quiet in (([], False), ([{'iid': 30, 'state': 'merged'}], False), ([{'iid': 31, 'state': 'opened'}], True)):
            with self.subTest(merge_requests=merge_requests):
                self.lab[closed_by] = merge_requests
                repo = state(issues=[lab_issue(20, ['agent:claimed'])])
                self.assertEqual((repo['release_issue'], repo['release_due'], repo['quiet']), (20, False, quiet))

    def test_a_verdict_on_a_merge_request_is_remembered(self):
        self.lab[lab(f'{lab_project("acme/tools/parser")}/merge_requests/1')] = merge_request(1)
        self.run_script('record', '--verdict', 'GitLab.com/acme/tools/parser', '1', 'sent-back')
        self.assertEqual(self.state()['verdicts'][PARSER]['1'], {'verdict': 'sent-back', 'sha': 'sha-1', 'base': 'main'})
        self.assertEqual(self.parser(prs=[merge_request(1)])['pull_requests'][0]['next'], 'rerun')
        self.assertEqual(self.parser(prs=[merge_request(1, sha='pushed')])['pull_requests'][0]['next'], 'gate')

    def test_a_record_needs_the_full_gitlab_name(self):
        for name in ('acme/tools/parser', 'gitlab.com/parser', 'gitlab.com//parser'):
            with self.subTest(name=name):
                out = self.run_script('record', '--served', name, check=False)
                self.assertNotEqual(out.returncode, 0)
                self.assertIn('gitlab.com/', out.stderr)
        self.run_script('record', '--served', PARSER, 'github.com/acme/units')
        self.assertEqual(set(self.state()['served']), {PARSER, 'acme/units'})

    def test_a_charter_name_that_is_no_repo_is_an_error(self):
        self.config('charters = ["gitlab.com/acme/maintaining", "acme/tools/parser"]')
        result, repos = self.observe()
        self.assertEqual([error['charter'] for error in result['errors']], ['acme/tools/parser'])
        self.assertEqual(set(repos), {PARSER, 'acme/units'})

    def test_a_read_that_fails_is_an_error_for_its_repo_not_an_empty_answer(self):
        project = lab_project('acme/tools/parser')
        for call in (lab_list(f'{project}/issues?state=opened'), lab_list(f'{project}/merge_requests?state=opened'),
                     lab(f'{project}/repository/commits/main')):
            with self.subTest(call=call):
                kept, self.lab[call] = self.lab[call], {'fails': 'glab: 429 Too Many Requests (HTTP 429)'}
                _, repos = self.observe()
                self.assertIn('HTTP 429', repos[PARSER]['error'])
                self.assertNotIn('error', repos['acme/units'])
                self.lab[call] = kept

    def test_a_forge_that_cannot_be_reached_leaves_the_other_one_observed(self):
        del self.lab[lab('user')]
        out = self.run_script(check=False)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn('glab auth status --hostname gitlab.com', out.stderr)
        self.config('charters = ["acme/maintaining", "gitlab.com/acme/maintaining"]')
        self.repo('acme/parser')
        result, repos = self.observe()
        self.assertEqual(set(repos), {'acme/parser', 'acme/units'})
        [error] = result['errors']
        self.assertEqual(error['charter'], 'gitlab.com/acme/maintaining')
        self.assertIn('glab auth status', error['error'])

    def test_a_github_only_setup_never_calls_glab(self):
        (self.base / 'bin' / 'glab').unlink()
        self.config('charters = ["acme/maintaining"]')
        self.repo('acme/parser')
        self.assertEqual(set(self.observe()[1]), {'acme/parser', 'acme/units'})

    def test_a_missing_glab_is_an_error_not_a_crash(self):
        (self.base / 'bin' / 'glab').unlink()
        out = self.run_script(check=False, path=str(self.base / 'bin'))
        self.assertNotEqual(out.returncode, 0)
        self.assertNotIn('Traceback', out.stderr)
        self.assertIn('glab', out.stderr)


class WindowTests(unittest.TestCase):
    def test_in_window(self):
        import datetime
        import importlib.util
        spec = importlib.util.spec_from_file_location('observe', SCRIPT)
        assert spec is not None and spec.loader is not None, SCRIPT
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        def at(clock):
            return datetime.datetime.combine(datetime.date(2026, 1, 5), datetime.time.fromisoformat(clock)).astimezone()

        self.assertTrue(module.in_window(['19:00', '05:00'], at('23:30')))
        self.assertTrue(module.in_window(['19:00', '05:00'], at('04:59')))
        self.assertFalse(module.in_window(['19:00', '05:00'], at('05:00')))
        self.assertFalse(module.in_window(['19:00', '05:00'], at('12:00')))
        self.assertTrue(module.in_window(['09:00', '17:00'], at('12:00')))
        self.assertTrue(module.in_window(None, at('12:00')))


if __name__ == '__main__':
    unittest.main()
