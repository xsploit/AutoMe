"""Verify the skill in a temporary Codex home without sending a model request."""
import json
import os
from pathlib import Path
import subprocess as sp
from tempfile import mkdtemp
import shutil
import threading
import time

ROOT = Path(__file__).resolve().parent


def probe(exe, env):
    proc = sp.Popen([exe, 'app-server'], env=env, stdin=sp.PIPE, stdout=sp.PIPE,
                    stderr=sp.DEVNULL, encoding='utf8')
    timer = threading.Timer(15, proc.kill)
    timer.start()
    def call(num, method, params):
        request = dict(method=method, params=params)
        if num:
            request['id'] = num
        print(json.dumps(request), file=proc.stdin, flush=True)
        if num:
            for line in proc.stdout:
                answer = json.loads(line)
                if answer.get('id') == num:
                    return answer['result']
            raise RuntimeError('No app-server reply')
    try:
        call(1, 'initialize', dict(clientInfo=dict(name='autome_verify',version='1.0'),
                                   capabilities=dict(experimentalApi=True)))
        call(None, 'initialized', {})
        hooks = call(2, 'hooks/list', {'cwds':[str(ROOT)]})['data'][0]['hooks']
        assert not any(h.get('pluginId') == 'autome@autome-local' for h in hooks)
        skills = call(3, 'skills/list', {'cwds':[str(ROOT)]})['data'][0]['skills']
        assert any(s['name'].split(':')[-1] == 'autome' for s in skills)
        print('PASS  Direct loop skill discovered without a Stop hook.')
    finally:
        timer.cancel()
        proc.stdin.close()
        try:
            proc.wait(timeout=3)
        except sp.TimeoutExpired:
            proc.kill()
            proc.wait()


def verify(home):
    exe = os.getenv('AUTOME_TEST_CLI') or os.getenv('CODEX_APP_RUNTIME_CLI_PATH') or 'codex.exe'
    env = dict(os.environ, CODEX_HOME=str(home))
    def cli(*args):
        return json.loads(sp.check_output([exe, 'plugin', *args, '--json'], env=env))
    cli('marketplace', 'add', str(ROOT))
    installed = Path(cli('add', 'autome@autome-local')['installedPath'])
    assert installed.is_relative_to(home)
    skill = installed/'skills'/'autome'/'SKILL.md'
    assert skill.read_bytes() == (ROOT/'plugins'/'autome'/'skills'/'autome'/'SKILL.md').read_bytes()
    probe(exe, env)


if __name__ == '__main__':
    home = Path(mkdtemp(dir=ROOT, prefix='AutoMe verification '))
    try:
        verify(home)
    finally:
        # App-server helpers may briefly retain a handle on Windows after shutdown.
        for attempt in range(31):
            try:
                shutil.rmtree(home)
                break
            except PermissionError:
                if attempt == 30:
                    raise
                time.sleep(.2)
