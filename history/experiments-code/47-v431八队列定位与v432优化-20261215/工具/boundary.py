from pathlib import Path
import tempfile,subprocess as sp
with tempfile.TemporaryDirectory() as t:
    d=Path(t)
    for p in Path('候选/source').glob('*.m'):
        s=p.read_text().replace('__attribute__((constructor))','')
        if p.name=='queue-candidate.m':
            i=s.index('static bool bcs_rate_guard_allow_tiered(')
            j=s.index('    if (critical) {',i)
            key='uint64_t now = (uint64_t)ts.tv_sec;'
            assert s[i:j].count(key)==1
            s=s[:i]+'static uint64_t fake_sec;\n'+s[i:j].replace(key,'uint64_t now = fake_sec;')+s[j:]
        (d/p.name).write_text(s)
    for opts in [['-O2'],['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all']]:
        exe=d/'boundary'
        sp.run(['clang',*opts,'-fno-objc-arc','-fobjc-weak','-fblocks','-I',d,'工具/boundary.m','-framework','Foundation','-framework','Metal','-framework','CoreFoundation','-framework','IOSurface','-o',exe],check=True)
        sp.run([exe],check=True,timeout=20)
