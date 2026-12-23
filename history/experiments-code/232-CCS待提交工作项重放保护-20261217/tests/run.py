from pathlib import Path
import subprocess as sp
src=Path('source/ASUSUiTimeoutDiag.hpp').read_text()
def between(a,b):return src[src.index(a):src.index(b,src.index(a))]
test=Path('tests/ccs.cpp').read_text().replace('/*STRUCTS*/',between('struct Stamp {','struct Buffer {')).replace('/*STAMP*/',between('static void stamp(','static void context(')).replace('/*BRIDGE*/',between('namespace Recovery =','// Single writer (owner)'))
Path('tmp/ccs.cpp').write_text(test)
for opt,flags in [('O2',['-O2']),('ASAN_UBSAN',['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all'])]:
 for case in ('unit','replay'):
    exe='tmp/'+case+'-'+opt
    cmd=['clang++','-std=c++17','-Wall','-Wextra','-Werror','-Isource',*flags,'tmp/ccs.cpp','-o',exe]
    args=[]
    if case=='unit':cmd.append('-DUNIT')
    else:args=['evidence/replay.csv',*[str(next(Path('..').glob(n+'-*/timeout-stranded-diag-v1.bin'))) for n in ('159','183')]]
    print(' '.join(cmd),flush=True)
    sp.run(cmd,check=True);sp.run([exe,*args],check=True)
