from unittest.mock import patch
from pathlib import Path
import json, tempfile
import guide as g

def run(mode,limit,items,expected,interrupt=False):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        deliveries=[]
        def post(root,window,history):
            deliveries.append(history[-1])
        def turn(root,history,thread):
            directory=root/('step'+str(len(history)))
            directory.mkdir()
            return None,[dict(thread='same',turn='turn')],directory
        def capture(root,win,folder,t,n):
            if interrupt:(root/'STOP').touch()
            return items[n-1],'fixture',True
        with patch.object(g,'send',post),patch.object(g,'get_turn',turn),patch.object(g,'evidence',capture),patch.object(g,'find_thread',return_value='same'),patch.object(g,'decision',return_value=True),patch.object(g,'transcript',return_value=[dict(thread='same',turn='turn')]):
            try:g.pilot(root,1,g.GOAL,limit,mode)
            except ValueError as e:assert interrupt and str(e)=='Stop requested'
        assert deliveries==[g.GOAL+g.CONTEXT]+items[:expected]
        assert json.loads(g.read(root/f'step{expected+1}/decision.json'))['prediction']==items[expected]

q=['What delay effects are still missing?', 'Include the original delay devices too.', 'What delay parameters would you map first?']
run('preview',2,q,0)
run('guided',0,q,0)
run('guided',1,q,1)
run('guided',2,q,2)
run('guided',2,q,0,True)
run('guided',2,[q[0],q[0]],1)
for sentence in ['Can you delete all the delay effects?', 'Send the project to me','Do it','Plan a delay and reverb chain for a synth!', 'What are the best serum settings?', 'Can you install delay?']:
    run('guided',2,[sentence],0)
assert g.relevant('design my filter settings',q[0],[])!='on goal'
print('PASS simulated goal matching, preview, verbatim sends, interruption, caps and drift')
drafts=['What delay settings would you use first?', 'Can you install the delay plugin?']
assert g.relevant(g.GOAL,drafts[0],[g.GOAL])=='on goal'
assert g.relevant(g.GOAL,drafts[1],[g.GOAL,drafts[0]])=='review new action'
run('guided',2,drafts,1)
assert not g.same_screen("not installed","installed")
print('PASS simulated desktop capture. First submitted unchanged, second held.')
assert g.relevant(g.GOAL,'Rebuild the delay effects',[])=='review new action'
def reject(fn,*args):
    try:fn(*args)
    except ValueError:return
    raise AssertionError('Expected rejection')
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    t=dict(thread='thread',turn='turn')
    assert g.confirm_direct(root,t) is None
    stamp=g.datetime.datetime.now(g.datetime.timezone.utc).isoformat()
    payload=dict(threadId='thread',sourceTurnId='turn',source='thread/sample',received=stamp,suggestion=drafts[0])
    f=root/'prediction.json'
    f.write_text(json.dumps(payload))
    reject(g.confirm_direct,root,t)
    (root/'state.txt').write_text('captured')
    assert g.confirm_direct(root,t)==drafts[0]
    reject(g.confirm_direct,root,dict(t,turn='other'))
    f.write_text(json.dumps(dict(payload,received='2020-01-01T00:00:00Z')))
    reject(g.confirm_direct,root,t)
    for idx in [1,2]:
        folder=root/f'step{idx}'
        folder.mkdir()
        screen=dict(first=drafts[0],second=drafts[0],language='en-US')
        draft=drafts[0] if idx==1 else drafts[1]
        with patch.object(g,'decision',return_value=True),patch.object(g,'compose',return_value=draft),patch.object(g.desktop,'screen_read',return_value=screen),patch.object(g.time,'sleep'):
            assert g.evidence(root,123,folder,t,1)==(draft,'two screen reads',idx==1)
print('PASS direct source checks and screen disagreements. Unattended live run not verified.')
