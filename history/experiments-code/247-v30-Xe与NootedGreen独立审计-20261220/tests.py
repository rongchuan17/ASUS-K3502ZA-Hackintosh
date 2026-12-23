from pathlib import Path as P
import subprocess,os,tempfile,shutil
D=P(__file__).resolve().parent
os.chdir(D.parent)
def one(p):return next(P().glob(p)).resolve()
fail=[]
def run(key,cmd):
    print('===',key,flush=True)
    p=subprocess.run(list(map(str,cmd)),timeout=250)
    if p.returncode:fail.append((key,p.returncode))
    print('EXIT',key,p.returncode,flush=True)
with tempfile.TemporaryDirectory(dir='/private/tmp') as td:
    t=P(td)
    for n,pattern,output in [(238,"238-*/tests/*offline.py","xe_v29_offline"),(244,"244-*/tests/test_metal_v444.py","metal_v444_offline")]:
        txt=one(pattern).read_text()
        old=f'({"D238" if n==238 else "V444"} / "tests/{output}.log")'
        assert txt.count(old)==1
        script=t/f'{n}.py'
        script.write_text(txt.replace(old,f'Path("{t}/{output}.log")'))
        run(n,['python3','-u',script])
    (t/'tests').mkdir()
    (t/'source').symlink_to(one('246-*/kernel/source'))
    for ext in ['py','cpp']:shutil.copy(one('237-*/tests/l3mocs.'+ext),t/'tests')
    run('L3', ['python3','-u',t/'tests/l3mocs.py'])
    for key,pattern,flags,args in [
        ('pci','246-*/kernel/tests/test_pci*.cpp',[],[]),
        ('orphan','246-*/kernel/tests/test_orphan*.cpp',[],[]),
        ('autoload','246-*/userland/tests/*unit.c',[],[]),
        ('hdr','246-*/userland/tests/*unit.m','-fblocks -fno-objc-arc -fobjc-weak -framework Foundation -framework CoreFoundation -framework IOSurface -framework Metal -framework QuartzCore -framework CoreGraphics'.split(),[]),
        ('ocl','239-*/tests/*offline.cpp',['-framework','CoreFoundation'],['/Library/GPUBundles/XeOpenCL/libCLVMIGCPlugin.dylib'])]:
        for mode,extra in [('O2',['-O2']),('asan',['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all']),('tsan',['-O1','-fsanitize=thread'])]:
            if mode=='tsan' and key!='hdr':continue
            name=key+'-'+mode
            exe=t/name
            run(name+'-build',(['clang++','-std=c++17'] if pattern.endswith('cpp') else ['clang'])+extra+flags+[one(pattern),'-o',exe])
            if exe.exists():run(name,[exe]+args)
print('failures',fail)
raise SystemExit(bool(fail))
