"""Windows integration check. Never submit a turn or change the user's profile."""
import datetime as dt
import json
import os
import sqlite3
from pathlib import Path
import subprocess as sp
import sys
from tempfile import TemporaryDirectory
import threading
import uuid

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'plugins' / 'autome'))
sys.dont_write_bytecode = True
import observer as obs
import companion
from unittest.mock import patch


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
        hook, = [h for h in hooks if h.get('pluginId') == 'autome@autome-local']
        assert hook['eventName'] == 'stop' and hook['trustStatus'] == 'untrusted'
        skills = call(3, 'skills/list', {'cwds':[str(ROOT)]})['data'][0]['skills']
        assert any(s['name'].split(':')[-1] == 'autome' for s in skills)
        print('PASS  Installed in temporary CODEX_HOME. Skill and untrusted Stop hook discovered.')
        return hook['command']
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
    command = probe(exe, env)
    thread, turn = str(uuid.uuid4()), str(uuid.uuid4())
    env.update(PLUGIN_ROOT=str(installed), CODEX_THREAD_ID=thread, LOCALAPPDATA=str(home))
    def action(arg):
        return sp.check_output([sys.executable,'-I',str(installed/'observer.py'), arg],
                               env=env, text=True).strip()
    def stop(session=thread, token=turn, **extra):
        payload = dict(session_id=session, turn_id=token, hook_event_name='Stop',
                       last_assistant_message='do not save', stop_hook_active=False, **extra)
        assert sp.check_output(command, input=json.dumps(payload), env=env, text=True).strip() == '{}'
    assert sp.check_output(command, env={k:v for k,v in env.items() if k!='PLUGIN_ROOT'},text=True).strip()=='{}'
    assert action('arm') == 'armed-for-one-stop'
    armed = home/'AutoMe'/'v1'/(thread+'.armed')
    armed.write_text('{"since":99999999999}')
    assert action('status') == 'arm-expired'
    armed.write_text('bad state')
    assert action('status') == 'invalid-target'
    stop()
    assert action('status') == 'not-armed'
    armed.write_text('{"since":0}')
    stop()
    assert action('status') == 'arm-expired'
    assert action('arm') == 'armed-for-one-stop'
    stop(agent_id='subagent')
    stop(str(uuid.uuid4()))
    assert action('status') == 'waiting-for-stop'
    stop()
    stop(token=str(uuid.uuid4()))
    assert action('status') == 'desktop-logs-unavailable'
    log = home/'Packages/OpenAI.Codex_test/LocalCache/Local/Codex/Logs/2026/12/23/codex-desktop-test.log'
    log.parent.mkdir(parents=True)
    def record(a=thread, b=turn, flag='false', delta=0):
        stamp = dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=delta)
        with log.open('a') as f:
            print(stamp.isoformat(), 'info [cumberbatch] cumberbatch_safety_decision',
                  'sourceThreadId='+a, 'sourceTurnId='+b, 'suppressed='+flag, file=f)
    record(a=str(uuid.uuid4()))
    record(b=str(uuid.uuid4()))
    record(delta=-900)
    record(delta=900)
    assert action('status') == 'no-matching-event'
    record()
    assert action('status') == 'native-candidate'
    record(flag='true')
    assert action('status') == 'suppressed'
    armed.with_suffix('.json').write_text(json.dumps(dict(thread=thread,turn='bad',since=0)))
    assert action('status') == 'invalid-target'
    assert action('cancel') == 'cleared' and action('status') == 'not-armed'
    print('PASS  Hook replay, one-shot selection, wrong session/turn, stale, suppressed, cancel.')
    log.write_text('')
    now=dt.datetime.now(dt.timezone.utc)
    def navigate(t):
        with log.open('a') as out:
            print(now.isoformat(),'info [electron-message-handler] IAB_LIFECYCLE received browser sidebar owner sync',
                  'browserTabId=null ownerRoutePath=/local/'+t,'windowId=1',file=out)
    def rejected(func):
        try:
            func()
        except companion.Unavailable:
            return
        raise AssertionError('expected rejection')
    navigate(thread)
    record()
    expected=dict(thread=thread,turn=turn,since=now.timestamp())
    def select(data=expected,offset=1):
        return companion.eligible([log],now.timestamp()+offset,data)
    assert select()[:2] == (thread,turn)
    rejected(lambda:select(dict(expected,turn=str(uuid.uuid4()))))
    rejected(lambda:select(dict(expected,thread=str(uuid.uuid4()))))
    rejected(lambda:select(dict(expected,since=now.timestamp()+2)))
    rejected(lambda:select(offset=700))
    record(flag='true')
    rejected(select)
    navigate(str(uuid.uuid4()))
    rejected(lambda:select(None))
    with patch.object(companion,'context',side_effect=[(1,2,3),(1,2,4)]), patch.object(companion,'read_field',return_value='sample'):
        rejected(lambda:companion.preview(home))
    log.write_text('')
    record()
    key = str(uuid.uuid4())
    saved = armed.with_suffix('.json')
    obs.save(saved,dict(expected,key=key))
    with patch.object(companion,'preview',side_effect=[sp.TimeoutExpired('reader',20),ValueError(), 'sample']), patch('time.sleep'):
        companion.wait_once(home,thread,key)
    assert json.loads(action('status'))['text']=='sample'
    assert action('cancel')=='cleared'
    assert action('watch')=='watching-one-turn'
    assert action('cancel')=='cleared'
    print('PASS  Watch launch, route change, suppression, stale event, wrong turn, cancel.')


if __name__ == '__main__':
    with TemporaryDirectory(dir=ROOT, prefix='AutoMe verification ') as tmp:
        verify(Path(tmp))
    paths = obs.log_files(Path(os.environ['LOCALAPPDATA']))
    real = {(a,b) for a,b,_,_ in obs.events(paths)}
    metadata = Path(os.getenv('CODEX_HOME', Path.home()/'.codex')) / 'turn_metadata_1.sqlite'
    if real and metadata.is_file():
        db = sqlite3.connect(metadata.as_uri()+'?mode=ro', uri=True)
        try:
            matches = sum(bool(db.execute(
                "select 1 from turns where turn_id=? and instr(rollout,?)>0 limit 1",
                (turn,thread)).fetchone()) for thread,turn in real)
        finally:
            db.close()
        print(f'{matches}/{len(real)} distinct prediction pairs matched independent turn metadata.')
        if matches * 2 <= len(real):
            raise SystemExit('Could not corroborate a majority of the sampled pairs')
    else:
        if '--require-real' in sys.argv:
            raise SystemExit('Real event and metadata check required but unavailable')
        print('SKIP  Desktop events or local turn metadata unavailable.')
    print('Live OCR is separate in verify_visible.py. No trusted Stop or submission performed.')
