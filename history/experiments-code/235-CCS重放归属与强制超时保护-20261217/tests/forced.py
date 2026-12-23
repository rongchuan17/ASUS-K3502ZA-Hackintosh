from pathlib import Path
import subprocess as sp
# Use the same interval model and real witness data, populating +90/+94/+98
# for each request. A timeout of the waiter is hypothetical.
old=next(Path('..').glob('231-*/source'))
model=next(Path('..').glob('233-*/model.cpp')).read_text()
model=model[:model.index('static void finishCases')]+model[model.index('static void scenario'):]
model=model[:model.index('    records(argv[1]')]+'    (void)argv;forceCases();\n'+model[model.index('    FILE *f=fopen("evidence/events.csv"'):]
model=model.replace('assert(argc==6)','assert(argc==1)').replace('const bool dup=run();','''request(31,localTimeout?4:2,localTimeout?0:2);
        const bool dup=run();
        if(FIX&&localTimeout)assert(!dup);''').replace('else assert(full==6','else if(FIX && race)assert(type4 && full>6);else assert(full==6')
for fix,folder in [(0,old),(1,Path('source'))]:
    src=(folder/'ASUSUiTimeoutDiag.hpp').read_text()
    def between(a,b):return src[src.index(a):src.index(b,src.index(a))]
    test=Path('tests/ccs.cpp').read_text().split('int main(int argc')[0]+'\n#endif\n'
    test=test.replace('static unsigned reads,','static unsigned upgradeAt;static bool changeInside;\nstatic unsigned reads,').replace('m={};ns=', 'upgradeAt=0;m={};ns=').replace('if (reads==mutateAt)','if (reads==upgradeAt)put(m.machine,0x600+31*4,4u);\n    if (reads==mutateAt)').replace('    scope->before.reserved','    if(changeInside)put(m.machine,0x600+31*4,4u);\n    scope->before.reserved')
    test=test.replace('/*STRUCTS*/',between('struct Stamp {','struct Buffer {')).replace('/*STAMP*/',between('static void stamp(','static void context(')).replace('/*BRIDGE*/',between('namespace Recovery =','// Single writer (owner)'))
    Path('tmp/forced.cpp').write_text(test+Path('tests/forced.cpp').read_text()+model)
    for mode,flags in [('O2',['-O2']),('ASAN_UBSAN',['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all'])]:
        print(folder,mode,flush=True)
        sp.run(['clang++','-std=c++17','-Wall','-Wextra','-Werror','-I'+str(folder),'-DFIX='+str(fix),*flags,'tmp/forced.cpp','-o','tmp/forced'],check=True)
        sp.run(['tmp/forced'],check=True)
