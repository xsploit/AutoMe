"""User goal -> native desktop prediction -> local relevance check -> bounded feedback."""
from pathlib import Path
import argparse, json, os, re, sys, time
BASE=Path(__file__).resolve().parent
import desktop
from desktop import read,write,require,check,decision,compose,transcript,send,relay_time
import datetime

GOAL='Plan a delay and reverb chain for a synth'
CONTEXT=' [Planning only throughout this chat. Answer in text. No tools, file changes or external actions.]'
FILLER=set('a an the that this these those at for from as all every any of on in into my i me you your please can could will would it and or to with without do get make have there'.split())
ALIAS={'fx':'effects','effect':'effects','vsts':'vst'}
DESIGN=set('effects devices device parameters routing order chain chains mixer parallel presets modules modulation controls plan list priority first next settings missing map mapping phase stages stage signal layout filters audio distortion reverb delay eq phaser compressor saturation native equivalents'.split())
WORDS=desktop.MUSIC_WORDS | DESIGN | set("""
them they their so then no dont don t have require requires requiring need needs installed
standalone independent independently host hosted hosting both instead original originals
rebuild rebuilt versions version rather than use using dependency dependencies external
inside integrated directly fully built own work works working outside
synth rhythm vst plugin plugins vst3 device module per patch patches map mapped match include
exactly complete which already are still need needed gaps gap coverage of what missing inside
does have has not yet only by would should could can list compare against original their names
each one current start prioritize main most important difference between path section sections
splitter spider combinator utility utilities dynamics mastering mclass classic modern legacy
scream maximizer equalizer rv ddl un efc ecf peq pulveriser quartet alligator echo vocoder
understand first next second break down give show detailed full order want me then vs like
""".split())
def tokens(text):
    return [ALIAS.get(w,w) for w in re.findall('[a-z]+',text.casefold())]
def relevant(goal,q,history):
    """Conservative, local steering. A suggestion is always captured before this runs."""
    if not isinstance(q,str) or not re.fullmatch(r"[A-Za-z0-9 ,.+%&'’()°/–−-]{10,360}[?!.]?",q):return 'review wording'
    words=set(tokens(q))
    goal_words=set(tokens(goal))-FILLER
    if any(tokens(q)==tokens(x) for x in history):return 'repeated request'
    if not ((goal_words & words) - {'rack','effects','vst','plugin'}):return 'goal drift or unclear reference'
    if words & {'rebuild','integrate','program','implement','extract','decompile','install','upload','download','delete','overwrite','publish','execute','deploy','send','purchase','buy'}:
        return 'review new action'
    if not words & DESIGN:return 'no specific sound-design request'
    if not words<=WORDS:return 'review unfamiliar wording or action'
    return 'on goal'

def save(folder,name,data):
    write(folder/name,json.dumps(data,ensure_ascii=False,indent=2))
def find_thread(root):
    logs=Path(os.environ['LOCALAPPDATA'])/'Codex'/'Logs'
    pid=int(read(root/'desktop.pid'))
    ids=[]
    for log in sorted(logs.glob(f'*/*/*/*-{pid}-t0-*.log'),key=lambda f:f.stat().st_mtime):
        ids.extend(re.findall(r'ownerRoutePath=/local/('+desktop.ID+r')\b',read(log)))
    require(len(set(ids))<=1,'Unexpected chat switch')
    return ids[-1] if ids else None
def get_turn(root,expected,thread):
    sessions=Path(os.environ.get('CODEX_HOME') or Path.home()/'.codex')/'sessions'
    end=time.monotonic()+200
    path=None
    while time.monotonic()<end:
        check(root)
        time.sleep(.35)
        thread=thread or find_thread(root)
        if not thread:continue
        path=path or next(sessions.glob('*/*/*/*-'+thread+'.jsonl'),None)
        if not path:continue
        try:turns=transcript(path,thread,expected)
        except json.JSONDecodeError:continue
        n=len(expected)
        if len(turns)!=n or 'input' not in turns[-1]:continue
        t=turns[-1]
        folder=root/f'step{n}'
        if not folder.exists():
            folder.mkdir()
            save(folder,'turn.json',dict(thread=thread,turn=t['turn']))
            tmp=root/f'watch{n}.pending'
            write(tmp,thread+' '+t['turn'])
            tmp.rename(root/f'watch{n}')
            print('Verified input',n,t['turn'],flush=True)
        require(json.loads(read(folder/'turn.json'))==dict(thread=thread,turn=t['turn']),'Changed turn')
        if not t.get('answer'):continue
        if not (folder/'answer.txt').exists():write(folder/'answer.txt',t['answer'])
        if decision(root,t):return path,turns,folder
    raise TimeoutError('No confirmed desktop prediction within 200 seconds')

def confirm_direct(folder,t):
    pred=folder/'prediction.json'
    state=folder/'state.txt'
    if not pred.exists() and not state.exists():return None
    require(pred.exists() and state.exists() and read(state)=='captured','Incomplete relay result')
    d=json.loads(read(pred))
    require(d['source']=='thread/sample' and d['threadId']==t['thread'] and d['sourceTurnId']==t['turn'],'Wrong sample')
    age=(datetime.datetime.now(datetime.timezone.utc)-relay_time(d['received'])).total_seconds()
    require(-1<=age<120,'Expired sample')
    return d['suggestion']

def same_screen(ocr,draft):
    return ocr.replace('’',"'").split()==draft.replace('’',"'").split()

def evidence(root,window,folder,t,n):
    for _ in range(20):
        check(root)
        time.sleep(.25)
        if (folder/'state.txt').exists() and read(folder/'state.txt')=='captured':break
    sample=confirm_direct(folder,t)
    source='thread/sample'
    if sample is None:
        source='two screen reads'
        screen=desktop.screen_read(root,window)
        if (folder/'visible.json').exists():
            require(json.loads(read(folder/'visible.json'))==screen,'Suggestion changed during pause')
        else:save(folder,'visible.json',screen)
        sample=screen['first']
        require(sample and sample not in ('Work with Codex','Do anything'),'No visible autocomplete')
    require(decision(root,t),'Lost desktop decision')
    q=compose(root,window,n+1,'-ReadSuggestion')
    write(folder/'native.txt',q)
    require(q,'No native text')
    # OCR spacing may differ at a line wrap. Preserve the exact Tab draft for sending.
    same=(sample==q if source=='thread/sample' else same_screen(sample,q))
    return q,source,same

def pilot(root,window,goal,limit,mode,resume=False):
    require(0<=limit<=2 and mode in ('guided','preview'),'Invalid controls')
    require(goal==goal.strip() and 1<=len(goal)<=500 and goal.isprintable() and not goal.startswith('/'),'Use a single plain-text goal')
    settings=dict(goal=goal,context=CONTEXT,max_followups=limit,mode=mode)
    expected=[goal+CONTEXT]
    thread=None
    if resume:
        require(json.loads(read(root/'settings.json'))==settings and read(root/'message1.txt')==expected[0],'Different test')
        require((root/'step1/visible.json').exists() and not any((root/p).exists() for p in ('step1/native.txt','message2.txt','step2')),'Not paused before first Tab')
        write(root/'resumed.txt','Rechecking visible text before first Tab')
    else:
        save(root,'settings.json',settings)
        send(root,window,expected)
    follow(root,window,goal,limit,mode,expected,thread)

def follow(root,window,goal,limit,mode,expected,thread):
    while True:
        n=len(expected)
        path,turns,folder=get_turn(root,expected,thread)
        t=turns[-1]
        thread=t['thread']
        if n>1:write(root/f'step{n-1}'/'delivery.txt','verified in chat history')
        q,source,same=evidence(root,window,folder,t,n)
        reason=relevant(goal,q,[goal,*expected[1:]])
        if not same:reason='capture disagreement'
        elif mode=='preview':reason='preview only'
        elif n>limit:reason='follow-up limit'
        save(folder,'decision.json',dict(prediction=q,source=source,matched=same,decision=reason))
        print(json.dumps(dict(step=n,prediction=q,decision=reason,source=source)),flush=True)
        if reason!='on goal':return
        check(root)
        require(find_thread(root)==thread and transcript(path,thread,expected)==turns and decision(root,t),'Conversation changed')
        require(confirm_direct(folder,t) in (None,q),'Late relay disagreement')
        expected.append(q)
        send(root,window,expected)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('run')
    ap.add_argument('window',type=int)
    ap.add_argument('--limit',type=int,choices=[0,1,2],default=0)
    ap.add_argument('--mode',choices=['guided','preview'],default='guided')
    ap.add_argument('--resume-before-tab',action='store_true')
    args=ap.parse_args()
    require(re.fullmatch('[a-f0-9]{32}',args.run),'Bad test profile')
    root=Path(os.environ['LOCALAPPDATA'])/'AutoMe/relay'/args.run
    require((root/'guided').is_file() and read(root/'guided')==read(root/'desktop.pid'),'Not a guided desktop')
    goal=(root/'goal.txt').read_text(encoding='utf8')
    pilot(root,args.window,goal,args.limit,args.mode,args.resume_before_tab)
