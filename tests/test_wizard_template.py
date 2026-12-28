import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

TEMPLATE = Path(__file__).resolve().parent.parent / 'skills' / 'wizard' / 'template.sh'

# A stand-in for `gh` and `glab`: logs each call with its input, and fails the ones the table names.
FAKE = '''#!/usr/bin/env python3
import json, os, sys
name = os.path.basename(sys.argv[0])
call = ' '.join([name, *sys.argv[1:]])
stdin = '' if 'auth' in sys.argv else sys.stdin.read()
with open(os.environ['FAKE_LOG'], 'a') as log:
    log.write(json.dumps([call, stdin]) + chr(10))
sys.exit(any(call.startswith(prefix) for prefix in json.loads(os.environ['FAKE_FAILS'])))
'''


@unittest.skipIf(sys.platform == 'win32', 'the wizard is a bash script')
class WizardForgeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        (self.base / 'bin').mkdir()
        for name in ('gh', 'glab'):
            fake = self.base / 'bin' / name
            fake.write_text(FAKE.replace('#!/usr/bin/env python3', f'#!{sys.executable}'))
            fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
        self.repo = self.base / 'repo'
        subprocess.run(['git', 'init', '-q', str(self.repo)], check=True)

    def run_library(self, script, origin=None, fails=()):
        """The writes of a wizard that runs `script`, and what it printed."""
        if origin:
            subprocess.run(['git', '-C', str(self.repo), 'remote', 'add', 'origin', origin], check=True)
        library = TEMPLATE.read_text().split('# STAGES: author this section.')[0]
        log = self.base / 'log'
        log.write_text('')
        out = subprocess.run(['bash', '-c', library + '\n' + script], capture_output=True, text=True, cwd=self.repo,
                             stdin=subprocess.DEVNULL, env={
                                 **os.environ, 'PATH': f'{self.base / "bin"}{os.pathsep}{os.environ["PATH"]}',
                                 'FAKE_LOG': str(log), 'FAKE_FAILS': json.dumps(list(fails))})
        self.assertEqual(out.returncode, 0, out.stderr)
        calls = [json.loads(line) for line in log.read_text().splitlines()]
        return [call for call in calls if ' auth ' not in call[0]], out.stdout

    def test_github_and_unknown_origins_use_gh(self):
        for origin in (None, 'git@github.com:acme/parser.git'):
            with self.subTest(origin=origin):
                writes, printed = self.run_library('set_secret KEY "s3cret value"; set_var MODE fast; finish', origin)
                self.assertEqual(writes, [['gh secret set KEY', 's3cret value'], ['gh variable set MODE --body fast', '']])
                self.assertIn('set 1 GitHub secret(s): KEY', printed)

    def test_a_fork_sets_its_own_secrets_and_not_upstreams(self):
        # With no project named, glab takes the remote called upstream.
        subprocess.run(['git', '-C', str(self.repo), 'remote', 'add', 'upstream', 'https://gitlab.com/acme/parser'], check=True)
        writes, _ = self.run_library('set_secret KEY s3cret-value; set_var MODE fast', 'https://gitlab.com/ada/parser',
                                     fails=['glab variable set'])
        self.assertEqual(len(writes), 4)
        self.assertTrue(all('-R https://gitlab.com/ada/parser' in call for call, _ in writes), writes)

    def test_a_gitlab_origin_uses_glab_and_keeps_the_secret_off_the_command_line(self):
        writes, printed = self.run_library('set_secret KEY \'s3$cret\'; set_var MODE fast; finish',
                                           'git@gitlab.com:acme/tools/parser.git')
        self.assertEqual(writes, [['glab variable set KEY -R git@gitlab.com:acme/tools/parser.git --masked --hidden --raw', 's3$cret'],
                                  ['glab variable set MODE -R git@gitlab.com:acme/tools/parser.git --raw', 'fast']])
        self.assertIn('set 1 GitLab secret(s): KEY', printed)

    def test_a_self_managed_host_that_glab_knows_is_gitlab(self):
        origin = 'https://user@code.example.com/acme/parser.git'
        writes, _ = self.run_library('set_var MODE fast', origin)
        self.assertEqual([call for call, _ in writes], [f'glab variable set MODE -R {origin} --raw'])

    def test_a_host_glab_does_not_know_stays_with_gh(self):
        writes, _ = self.run_library('set_var MODE fast', 'ssh://git@code.example.com:22/acme/parser.git',
                                     fails=['glab auth status --hostname code.example.com'])
        self.assertEqual([call for call, _ in writes], ['gh variable set MODE --body fast'])

    def test_a_variable_that_exists_is_updated(self):
        writes, printed = self.run_library('set_secret KEY s3cret-value; set_var MODE fast', 'https://gitlab.com/acme/parser',
                                           fails=['glab variable set'])
        self.assertEqual([write for write in writes if 'update' in write[0]],
                         [['glab variable update KEY -R https://gitlab.com/acme/parser --masked --raw', 's3cret-value'],
                          ['glab variable update MODE -R https://gitlab.com/acme/parser --raw', 'fast']])
        self.assertNotIn('skipped', printed)

    def test_a_secret_gitlab_will_not_mask_is_skipped_never_stored_unmasked(self):
        writes, printed = self.run_library('set_secret KEY short; finish', 'https://gitlab.com/acme/parser',
                                           fails=['glab variable'])
        self.assertTrue(all('--masked' in call for call, _ in writes), writes)
        self.assertIn('skipped GitLab secret KEY', printed)
        self.assertIn('8 characters', printed)
        self.assertNotIn('short', printed)


if __name__ == '__main__':
    unittest.main()
