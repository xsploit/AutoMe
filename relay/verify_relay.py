"""Protocol tests with a local fixture and a real CLI initialize. No model calls."""
import datetime as dt
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time
import uuid

if '--fixture' in sys.argv:
    for raw in sys.stdin.buffer:
        if raw.startswith(b'echo:'):
            sys.stdout.buffer.write(raw)
            sys.stdout.buffer.flush()
            continue
        msg=json.loads(raw)
        if msg['method']=='turn/start':
            print(json.dumps(dict(id=msg['id'],result=dict(turn=dict(id=os.environ['FIXTURE_TURN'])))),flush=True)
            continue
        turn=msg['params']['expectedTurnId']
        wording='Try the next take 🎹' if isinstance(msg['id'],str) else 'Unrelated '+str(msg['id'])
        result=dict(text=json.dumps({'suggestion':wording}),sourceTurnId=turn)
        if msg['id']==9: result['sourceTurnId']=str(uuid.uuid4())
        if msg['id']==10: result['text']='wrong format'
        if msg['id']==11: result['text']=None
        if msg['id']==12: result['text']=json.dumps({'suggestion':''})
        unrelated=dict(result,text=json.dumps({'suggestion':'Unmatched response ID'}))
        print(json.dumps({'id':'unmatched','result':unrelated}),flush=True)
        print(json.dumps({'id':msg['id'],'result':result}),flush=True)
    sys.exit()

ROOT=Path(__file__).resolve().parent
EXE=ROOT/'bin/Release/net10.0/AutoMeRelay.exe'
CLI=os.environ.get('CODEX_APP_RUNTIME_CLI_PATH') or os.getenv('AUTOME_TEST_CLI')
env=dict(os.environ,LIB='')
sp.run(['dotnet','build',str(ROOT/'AutoMeRelay.csproj'),'-c','Release','--nologo','-v:q','-m:1','-p:UseSharedCompilation=false','--disable-build-servers'],env=env,check=True,timeout=90)
thread,turn=str(uuid.uuid4()),str(uuid.uuid4())

def setup(path, cli):
    (path/'desktop.pid').write_text('1234')
    return dict(env,AUTOME_THREAD=thread,AUTOME_TURN=turn,AUTOME_REAL_CLI=cli,AUTOME_OUT=str(path),AUTOME_LOGS=str(path))

def exercise(suppress,next_turn=False,duplicate=False):
    with tempfile.TemporaryDirectory(prefix='relay tests ') as tmp:
        d=Path(tmp)
        params=setup(d,sys.executable)
        if next_turn:
            params.update(AUTOME_THREAD="next",AUTOME_TURN="next",FIXTURE_TURN=turn)
        proc=sp.Popen([EXE,'-u',__file__,'--fixture','app-server'],env=params,
                      stdin=sp.PIPE,stdout=sp.PIPE)
        import threading
        deadline=threading.Timer(20,proc.kill)
        deadline.start()
        try:
            if next_turn:
                for changes in [dict(input=[]),dict(input=[dict(type='text')],turnTrigger='automation_heartbeat_1')]:
                    ignored=dict(method='turn/start',id=77,params=dict(threadId=thread,**changes))
                    proc.stdin.write((json.dumps(ignored)+'\n').encode())
                    proc.stdin.flush()
                    assert json.loads(proc.stdout.readline())['id']==77
                    assert (d/'state.txt').read_text()=='connected'
                command=dict(method='turn/start',id=0,params=dict(threadId=thread,input=[dict(type='text',text='fixture')]))
                proc.stdin.write((json.dumps(command)+'\n').encode())
                proc.stdin.flush()
                assert json.loads(proc.stdout.readline())['result']['turn']['id']==turn
                assert (d/'state.txt').read_text()=='turn-matched'
            def send(i,**kwargs):
                p=dict(threadSource='composer_predictions',turnTrigger='composer_predictions',
                       threadId=thread,expectedTurnId=turn,prompt='test-input-never-saved')
                p.update(kwargs)
                frame=(json.dumps(dict(method='thread/sample',params=p,id=i))+'\n').encode()
                for chunk in (frame[:21],frame[21:]):
                    proc.stdin.write(chunk)
                    proc.stdin.flush()
                assert json.loads(proc.stdout.readline())['id']=='unmatched'
                assert json.loads(proc.stdout.readline())['id']==i
            # Use communicate on a separate fixture for large frames to avoid blocking on a full pipe.
            expected_state='turn-matched' if next_turn else 'connected'
            for i,change in enumerate([dict(threadId=str(uuid.uuid4())),dict(expectedTurnId=str(uuid.uuid4())),
                                       dict(turnTrigger='unrelated'),dict(threadSource='other')],4):
                send(i,**change)
                assert (d/'state.txt').read_text()==expected_state
            for n in (9,10,11,12):
                send(n)
                assert (d/'state.txt').read_text()=={9:'no-result',10:'invalid-suggestion',11:'no-result',12:'no-suggestion'}[n]
            send('thread/sample:'+str(uuid.uuid4()))
            assert (d/'state.txt').read_text()=='response-matched'
            assert not (d/'prediction.json').exists()
            if duplicate:
                send(27)
                assert (d/'state.txt').read_text()=='ambiguous-samples'
            now=dt.datetime.now(dt.timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')
            marker=f'{now} info [cumberbatch] cumberbatch_safety_decision sourceThreadId={thread} sourceTurnId={turn} suppressed='
            log=d/'codex-desktop-example-1234-t0-test.log'
            log.write_text(marker.replace(turn,str(uuid.uuid4()))+'false\n')
            time.sleep(.5)
            assert not (d/'prediction.json').exists()
            decision_time=dt.datetime.now(dt.timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')
            log.write_text(marker.replace(now,decision_time)+('true' if suppress else 'false')+'\n')
            if duplicate:
                time.sleep(.5)
                assert not (d/'prediction.json').exists()
                return
            for _ in range(60):
                if (d/'state.txt').read_text() in ('suppressed','captured'): break
                time.sleep(.05)
            assert (d/'state.txt').read_text()==('suppressed' if suppress else 'captured')
            assert (d/'prediction.json').exists()!=suppress
            if not suppress:
                data=json.loads((d/'prediction.json').read_text(encoding='utf8'))
                assert data['suggestion']=='Try the next take 🎹' and data['sourceTurnId']==turn
            assert all(b'test-input-never-saved' not in f.read_bytes() for f in d.iterdir())
        finally:
            proc.stdin.close()
            proc.wait(timeout=8)
            deadline.cancel()
        raw=b'echo:'+b'x'*1200000+b'\r\necho:after\n'
        assert sp.check_output([EXE,'-u',__file__,'--fixture','app-server'],env=setup(d,sys.executable),input=raw,timeout=10)==raw
        assert (d/'state.txt').read_text()==('suppressed' if suppress else 'captured')
        (d/'relay.claim').unlink()
        assert sp.check_output([EXE,'-u',__file__,'--fixture','app-server'],env=setup(d,sys.executable),input=raw,timeout=10)==raw

def music():
    with tempfile.TemporaryDirectory(prefix='MULTI fixture ') as tmp:
        d=Path(tmp)
        settings=setup(d,sys.executable)
        settings.update(AUTOME_MULTI='1',AUTOME_THREAD='next',AUTOME_TURN='next')
        proc=sp.Popen([EXE,'-u',__file__,'--fixture','app-server'],env=settings,stdin=sp.PIPE,stdout=sp.PIPE)
        import threading
        timer=threading.Timer(20,proc.kill)
        timer.start()
        try:
            for n in (1,2):
                t=str(uuid.uuid4())
                folder=d/f'step{n}'
                folder.mkdir()
                (d/f'watch{n}').write_text(thread+' '+t)
                params=dict(threadSource='composer_predictions',turnTrigger='composer_predictions',threadId=thread,expectedTurnId=t)
                proc.stdin.write((json.dumps(dict(method='thread/sample',params=params,id=str(n)))+'\n').encode())
                proc.stdin.flush()
                assert json.loads(proc.stdout.readline())['id']=='unmatched'
                assert json.loads(proc.stdout.readline())['id']==str(n)
                time.sleep(.15)
                now=dt.datetime.now(dt.timezone.utc).isoformat()
                (d/f'codex-desktop-example-1234-t0-{n}.log').write_text(f'{now} info [cumberbatch] cumberbatch_safety_decision sourceThreadId={thread} sourceTurnId={t} suppressed=false\n')
                for _ in range(60):
                    if (folder/'prediction.json').exists():break
                    time.sleep(.05)
                assert json.loads((folder/'prediction.json').read_text())['sourceTurnId']==t
            proc.stdin.write((json.dumps(dict(method='turn/interrupt',params=params,id='interrupt'))+'\n').encode())
            proc.stdin.flush()
            assert json.loads(proc.stdout.readline())['id']=='unmatched'
            assert json.loads(proc.stdout.readline())['id']=='interrupt'
            assert (d/'interrupted').read_text()=='stop'
        finally:
            proc.stdin.close()
            proc.wait(timeout=8)
            timer.cancel()
    print('PASS two armed music samples and interruption')

music()
exercise(False)
exercise(True)
exercise(False,True)
exercise(False,duplicate=True)
print('PASS fixture: filtered requests, Unicode, chunking, null/malformed, long frames, suppressed and accepted')
if not CLI:
    raise SystemExit('Set AUTOME_TEST_CLI to the official codex.exe path.')
with tempfile.TemporaryDirectory(dir=ROOT) as scratch:
    env2=setup(Path(scratch),CLI)
    env2['CODEX_HOME']=scratch
    version=sp.check_output([CLI,'--version'],env=env2)
    assert version and sp.check_output([EXE,'--version'],env=env2)==version
    p=sp.Popen([EXE,'app-server'],stdin=sp.PIPE,stdout=sp.PIPE,env=env2)
    import threading
    timer=threading.Timer(12,p.kill)
    timer.start()
    try:
        payload=dict(method='initialize',id=1,params=dict(clientInfo=dict(name='relay_verification',version='1.0')))
        p.stdin.write((json.dumps(payload)+'\n').encode())
        p.stdin.flush()
        response=json.loads(p.stdout.readline())
        assert response.get('id')==1 and 'result' in response
    finally:
        p.stdin.close()
        p.wait(timeout=8)
        timer.cancel()
print('PASS official CLI version and app-server initialize')
