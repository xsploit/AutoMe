"""Opt-in test against ONE already visible prediction. Never send or accept it."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys
import time
from unittest.mock import patch

sys.dont_write_bytecode=True
root=Path(__file__).resolve().parent
plugin=root/'plugins'/'autome'
sys.path.insert(0,str(plugin))
import companion
import observer

def run():
    local=Path(os.environ['LOCALAPPDATA'])
    pid,hwnd,(thread,turn,stamp,route)=companion.context(local,None)
    original=companion.preview(local)
    print('Live display captured twice at different scales. Characters:',len(original))
    with TemporaryDirectory(dir=root) as folder:
        scratch=Path(folder)
        # Only copy the matching log metadata, never a complete desktop log or any conversation.
        for path in observer.log_files(local):
            if f'-{pid}-t0-' not in path.name:
                continue
            lines=[]
            with path.open('rb') as stream:
                for line in stream:
                    if (b'ownerRoutePath=/local/'+thread.encode() in line or
                        (b'[cumberbatch] cumberbatch_safety_decision ' in line and turn.encode() in line)):
                        lines.append(line)
            if lines:
                dest=scratch/path.relative_to(local)
                dest.parent.mkdir(parents=True,exist_ok=True)
                dest.write_bytes(b''.join(lines))
        env=dict(os.environ,LOCALAPPDATA=str(scratch),CODEX_THREAD_ID=thread)
        def action(name):
            return subprocess.check_output([sys.executable,'-I','-B',str(plugin/'observer.py'),name],env=env,text=True).strip()
        # The prediction predates this test. Replay Stop just before the original event.
        with patch('observer.time.time',return_value=stamp-1):
            observer.run('arm',scratch,thread)
            observer.run('stop',scratch,thread,{'hook_event_name':'Stop','turn_id':turn})
        target=scratch/'AutoMe'/'v1'/(thread+'.json')
        key=json.loads(target.read_text())['key']
        worker=subprocess.Popen([sys.executable,'-I','-B',str(plugin/'companion.py'),'--wait',thread,key],env=env)
        try:
            worker.wait(timeout=24)
            assert worker.returncode==0
            value=json.loads(action('status'))
            assert original==value['text']
            assert companion.context(local,None)==(pid,hwnd,(thread,turn,stamp,route))
            print('PASS  Replayed Stop with real desktop event and live reader. Status matched direct capture.')
        finally:
            action('cancel')
            if worker.poll() is None:
                worker.wait(timeout=23)
        assert not target.with_suffix('.preview').exists()
        print('PASS  Temporary preview cleared. No chat action.')
if __name__=='__main__':
    run()
