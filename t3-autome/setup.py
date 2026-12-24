"""Install the manual T3 workflow without replacing an existing installation."""
import argparse
import os
from pathlib import Path
import shutil
import sys

def install(base, profile, codex, claude, node):
    base=base.resolve()
    destinations={
        base/'codex.path': str(codex.resolve()),
        base/'claude.path': str(claude.resolve()),
        base/'node.path': str(node.resolve()),
        profile/'autome-guided.path': str(base),
        profile/'workflows/autome-guided.ts': (base/'autome-guided.ts').read_text(encoding='utf8'),
    }
    for item in (codex,claude,node):
        if not item.is_file() or item.suffix.lower()!='.exe':
            raise ValueError(f'Provide the full path to the executable for {item.name}')
    for path,data in destinations.items():
        if path.exists() and path.read_text(encoding='utf8').strip()!=data.strip():
            raise ValueError(f'Existing configuration differs. Review it before replacing {path}')
    for path,data in destinations.items():
        if not path.exists():
            path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('x',encoding='utf8') as f:
                f.write(data)

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--codex',type=Path,default=shutil.which('codex.exe') or 'codex.exe')
    ap.add_argument('--claude',type=Path,default=shutil.which('claude.exe') or Path.home()/'.local/bin/claude.exe')
    ap.add_argument('--node',type=Path,default=shutil.which('node.exe') or 'node.exe')
    args=ap.parse_args()
    if os.name!='nt':sys.exit('The live workflow requires Windows.')
    try:install(Path(__file__).resolve().parent,Path.home()/'.t3',args.codex,args.claude,args.node)
    except (ValueError,OSError) as exc:sys.exit(str(exc))
    print('Installed autome-guided. No run started.')
