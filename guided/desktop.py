"""Windows desktop, transcript and prediction checks used by Guided mode."""
import argparse, datetime, json, os, re, subprocess, time
from pathlib import Path
BASE=Path(__file__).resolve().parent
ID=r'[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}'
def require(ok,why):
    if not ok: raise ValueError(why)
def write(path,data):
    with path.open('x',encoding='utf8') as f: f.write(data)
def read(path): return path.read_text(encoding='utf8').strip()
MUSIC_WORDS=set("""
what how can could would should which where much many are is be you i use put set choose
recommend suggest try give me my for this the that as close possible to get match with without
in on into at by between across it its them a b c an of or and both each all two three first second
third same different now next do including keep if from like more less exact specific starting
rack version versions
vocal sound sounds routing modulation mod modulators source destination amount amounts
osc oscillator oscillators carrier wavetable index pitch detune cents octave semitones tuning
square pwm sine sines fm lfo ramp envelope attack decay sustain release retrigger rate speed
frequency frequencies resonance phase cutoff filter filters low high pass band gain depth
feedback mix dry wet width pan stereo mono time times timing delay reverb phaser eq pre
return returns parallel serial straight chain sub bass tap copy balance volume db ms hz khz
level levels parameters settings setting value values macro macros midi bpm notes note
distortion scream damage drive unison chorus bbd room imager sweep peaks peak q movement
hey yo bro please yeah ok okay lets put bring add include cover recreate give need want
everything whole full missing remaining original those these other every effects effect fx chain
devices device also too there together rack racks sounds versions presets order paths sends
""".split())
def transcript(path,thread,expected):
    turns=[]
    for line in read(path).splitlines():
        data=json.loads(line)
        if data['type']=='response_item':
            require(data['payload'].get('type') in ('additional_tools','message','reasoning'),'Unexpected response or tool call')
        if data['type']!='event_msg':continue
        p=data['payload']
        if p['type'] in ('item_started','item_completed'):
            require(p['item']['type'] in ('UserMessage','AgentMessage','Reasoning'),'Tool or unexpected item')
        if p['type']=='task_started':
            require(len(turns)<len(expected) and re.fullmatch(ID,p['turn_id']),'Unexpected turn')
            turns.append(dict(thread=thread,turn=p['turn_id']))
        if p['type'] in ('turn_aborted','task_interrupted','exec_command_begin','patch_apply_begin'):raise ValueError('Session interrupted or tool use')
        if p['type']=='item_completed' and p['item']['type']=='UserMessage':
            item=p['item']['content']
            require(turns and 'input' not in turns[-1] and p['thread_id']==thread and p['turn_id']==turns[-1]['turn'] and len(item)==1 and item[0]['type']=='text' and item[0]['text'].strip()==expected[len(turns)-1],'Unexpected input')
            turns[-1]['input']=item[0]['text'].strip()
        if p['type']=='task_complete':
            require(turns and turns[-1]['turn']==p['turn_id'],'Wrong completion')
            turns[-1]['answer']=p.get('last_agent_message')
    return turns
def relay_time(text):
    # System.Text.Json omits trailing zeros, up to seven decimal places.
    match=re.fullmatch(r'(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,7}))?(?:Z|\+00:00)',text)
    require(match,'Invalid UTC timestamp')
    fraction=(match[2] or '').ljust(6,'0')[:6]
    return datetime.datetime.fromisoformat(f'{match[1]}.{fraction}+00:00')
def check(root):
    require(not any((root/f).exists() for f in ['STOP','interrupted']),'Stop requested')
def decision(root,t):
    pid=int(read(root/'desktop.pid'))
    logs=Path(os.environ['LOCALAPPDATA'])/'Codex'/'Logs'
    marker=f"cumberbatch_safety_decision sourceThreadId={t['thread']} sourceTurnId={t['turn']} suppressed="
    flags=[line.split(marker)[1].split()[0] for f in logs.glob(f'*/*/*/*-{pid}-t0-*.log') for line in read(f).splitlines() if marker in line]
    require(not flags or flags==['false'],'Suppressed or ambiguous')
    return bool(flags)
def compose(root,window,n,action):
    check(root)
    return subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-File',str(BASE/'compose.ps1'),'-Run',root.name,'-Step',str(n),'-Window',str(window),action],check=True,timeout=20,stdout=subprocess.PIPE,encoding='utf8').stdout.strip()
def send(root,window,expected):
    n=len(expected)
    require(1<=n<=3,'Maximum two follow-ups')
    check(root)
    write(root/f'message{n}.txt',expected[-1])
    compose(root,window,n,'-Submit')
def screen_read(root,window):
    reader=BASE.parent/'plugins/autome/capture.ps1'
    output=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-File',str(reader),'-Owner',str(int(read(root/'desktop.pid'))),'-Window',str(window)],check=True,timeout=20,stdout=subprocess.PIPE,encoding='utf8')
    data=json.loads(output.stdout)
    require(data['first']==data['second'],'Inconsistent screen reads')
    return data
