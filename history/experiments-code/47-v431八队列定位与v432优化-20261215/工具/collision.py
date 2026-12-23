from pathlib import Path
import tempfile,subprocess as sp
with tempfile.TemporaryDirectory() as t:
    d=Path(t)
    for p in Path('候选/source').glob('*.m'):
        s=p.read_text().replace('__attribute__((constructor))','')
        (d/p.name).write_text(s)
    for opts in [['-O2'],['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all']]:
        exe=d/'collision'
        sp.run(['clang',*opts,'-fno-objc-arc','-fobjc-weak','-fblocks','-I',d,'工具/collision.m','-framework','Foundation','-framework','Metal','-framework','CoreFoundation','-framework','IOSurface','-o',exe],check=True)
        sp.run([exe],check=True,timeout=20)
