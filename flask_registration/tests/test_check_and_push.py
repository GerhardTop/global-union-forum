"""scripts/check_and_push.sh (31 December 2026): one session at a time over all
the folders of the repository, the newest main in the branch, a push to main,
never a forced one. Runs in small git repositories of its own, with a fake
pytest; never the real remote."""
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import time

import pytest

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / 'scripts' / 'check_and_push.sh'

# "-m pytest" runs the file .fake_pytest of the folder; anything else is the real Python.
FAKE_PYTHON = f'''#!/bin/sh
if [ "$1" = "-m" ] && [ "$2" = "pytest" ]; then exec sh ./.fake_pytest; fi
exec "{sys.executable}" "$@"
'''


class Folder:
    def __init__(self, path, env):
        self.path, self.env, self.app = path, env, path / 'flask_registration'

    def git(self, *args):
        return subprocess.run(['git', *args], cwd=self.path, env=self.env, check=True, capture_output=True,
                              text=True).stdout.strip()

    def commit(self, name):
        (self.app / name).write_text(name)
        self.git('add', f'flask_registration/{name}')
        self.git('commit', '-q', '-m', name)
        return self.git('rev-parse', 'HEAD')

    def tools(self, pytest_body='echo "1 passed"\n'):
        binaries = self.app / '.venv' / 'bin'
        binaries.mkdir(parents=True, exist_ok=True)
        (binaries / 'python').write_text(FAKE_PYTHON)
        (binaries / 'python').chmod(0o755)
        (self.app / '.fake_pytest').write_text(pytest_body)

    def start(self):
        return subprocess.Popen(['bash', str(self.app / 'scripts' / 'check_and_push.sh')], cwd=self.path,
                                env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def run(self):
        process = self.start()
        output = process.communicate(timeout=60)[0]
        return process.returncode, output


@pytest.fixture
def world(tmp_path):
    """(the remote, folder one, folder two): two worktrees of one repository, each on a branch."""
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1', GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@t.invalid',
               GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@t.invalid', GUF_SERIAL='1')
    remote = tmp_path / 'remote.git'
    subprocess.run(['git', 'init', '-q', '--bare', '-b', 'main', str(remote)], env=env, check=True)
    one = Folder(tmp_path / 'one', env)
    subprocess.run(['git', 'init', '-q', '-b', 'main', str(one.path)], env=env, check=True)
    (one.app / 'scripts').mkdir(parents=True)
    for name in ('app', 'tests'):
        (one.app / name).mkdir()
        (one.app / name / 'keep').write_text('')
    shutil.copy(SCRIPT, one.app / 'scripts')
    (one.path / '.gitignore').write_text('.venv\n.fake_pytest\n.check_and_push.log\nstarted\n')
    one.git('add', '.')
    one.git('commit', '-q', '-m', 'start')
    one.git('remote', 'add', 'origin', str(remote))
    one.git('push', '-q', 'origin', 'main')
    one.git('switch', '-q', '-c', 'first')
    one.git('worktree', 'add', '-q', '-b', 'second', str(tmp_path / 'two'), 'main')
    two = Folder(tmp_path / 'two', env)
    one.tools()
    two.tools()

    def main():
        return subprocess.run(['git', 'rev-parse', 'main'], cwd=remote, env=env, check=True, capture_output=True,
                              text=True).stdout.strip()

    return main, one, two


def _wait_for(path, seconds=20):
    end = time.monotonic() + seconds
    while not path.exists():
        assert time.monotonic() < end, f'{path} did not come'
        time.sleep(0.05)


def test_a_green_run_pushes_the_commit_to_main(world):
    main, one, _two = world
    commit = one.commit('a')
    code, output = one.run()
    assert code == 0 and main() == commit, output
    code, output = one.run()
    assert code == 0 and 'Nothing to push' in output


def test_a_red_run_pushes_nothing(world):
    main, one, _two = world
    before = main()
    one.commit('a')
    one.tools('echo "FAILED x"; exit 1\n')
    code, output = one.run()
    assert code == 1 and 'nothing pushed' in output and main() == before


def test_the_newest_main_has_to_be_in_the_branch(world):
    main, one, two = world
    first = one.commit('a')
    two.commit('b')
    assert one.run()[0] == 0
    code, output = two.run()
    assert code == 1 and 'main has commits that are not in your branch' in output and main() == first
    two.git('merge', '-q', '--no-edit', 'origin/main')
    assert two.run()[0] == 0 and main() == two.git('rev-parse', 'HEAD')


def test_main_that_moves_during_the_run_is_not_overwritten(world):
    """Someone pushes without the script while the suite runs."""
    main, one, two = world
    one.commit('a')
    other = two.commit('b')
    one.tools(f'cd "{two.path}" && git push -q origin second:main; echo "1 passed"\n')
    code, output = one.run()
    assert code == 1 and 'not in your branch' in output and main() == other


def test_one_session_at_a_time_and_a_killed_one_leaves_no_lock(world):
    main, one, two = world
    before = main()
    one.commit('a')
    commit = two.commit('b')
    one.tools('touch started; exec sleep 10\n')
    running = one.start()
    try:
        _wait_for(one.app / 'started')
        code, output = two.run()
        assert code == 1 and 'another session is pushing' in output and main() == before
        assert 'Folder one, branch first' in output
    finally:
        running.send_signal(signal.SIGKILL)   # no chance to clean up
        running.wait(10)
    running.stdout.close()
    code, output = two.run()
    assert code == 0 and main() == commit, output


def test_never_a_forced_push():
    lines = [line for line in SCRIPT.read_text().splitlines() if line.strip().startswith('git push')]
    assert lines == ['git push --no-force origin "$HEAD_BEFORE:refs/heads/main"']
