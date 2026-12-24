"""Exercise workflow installation against a disposable directory only."""
from pathlib import Path
from tempfile import TemporaryDirectory
import importlib.util

root=Path(__file__).resolve().parents[1]/'t3-autome'
spec=importlib.util.spec_from_file_location('autome_setup',root/'setup.py')
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
with TemporaryDirectory(prefix='AutoMe setup ') as tmp:
    base=Path(tmp)/'sample project'
    base.mkdir()
    (base/'autome-guided.ts').write_bytes((root/'autome-guided.ts').read_bytes())
    profile=Path(tmp)/'test profile'
    tools=[base/(name+'.exe') for name in ('codex','claude','node')]
    for exe in tools:exe.touch()
    for _ in range(2):module.install(base,profile,*tools)
    assert (profile/'autome-guided.path').read_text()==str(base.resolve())
    assert (profile/'workflows/autome-guided.ts').read_text(encoding='utf8')==(base/'autome-guided.ts').read_text(encoding='utf8')
    for exe in tools:assert exe.with_suffix('.path').read_text()==str(exe.resolve())
    (profile/'autome-guided.path').write_text('another checkout')
    try:module.install(base,profile,*tools)
    except ValueError:pass
    else:raise AssertionError('conflicting target was not held')
    assert (profile/'autome-guided.path').read_text()=='another checkout'
    assert not (base/'runs').exists()
    print('PASS manual workflow setup, repeat install and conflict protection')
