"""Manually start one review workflow using the T3 Nightly CLI."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('goal',help='One plain-text goal')
    parser.add_argument('--mode',default='each',choices=['each','batch','gpt'])
    parser.add_argument('--code',action='store_true',help='Save generated source in a new run folder')
    args=parser.parse_args()
    if os.name!='nt':sys.exit('The live workflow requires Windows.')
    base=Path(__file__).resolve().parent
    home=Path.home()/'.t3'
    config=home/'autome-guided.path'
    installed=home/'workflows/autome-guided.ts'
    if not config.exists() or Path(config.read_text(encoding='utf8').strip())!=base or not installed.exists() or installed.read_text(encoding='utf8')!=(base/'autome-guided.ts').read_text(encoding='utf8'):
        sys.exit('Run setup.py first. This checkout must match the installed workflow.')
    app=Path(os.environ['LOCALAPPDATA'])/'Programs/t3code'
    exe=app/'T3 Code (Nightly).exe'
    cli=app/'resources/server.asar/apps/server/dist/bin.mjs'
    if not exe.is_file():sys.exit('Expected T3 Code Nightly in '+str(app))
    env=dict(os.environ,ELECTRON_RUN_AS_NODE='1',T3CODE_DESKTOP_CLI_LAUNCHER='1',
             T3CODE_HOME=str(home),T3CODE_CLI_PATH=str(home/'bin/t3.cmd'))
    payload=json.dumps(dict(goal=args.goal,mode=args.mode,code=args.code))
    return subprocess.call([exe,cli,'workflow','start','autome-guided','--key',str(uuid.uuid4()),'--input',payload,'--json'],env=env)
if __name__=='__main__':
    sys.exit(main())
