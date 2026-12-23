import subprocess as sp, struct, os, time, json, re
from pathlib import Path
def snapshot():
    b=sp.check_output(['/usr/sbin/sysctl','-b','debug.xepm.sensors'])
    temp=struct.unpack_from('<4I',b)[3]
    keys=('xe-rec-resets','xe-wake-timeout-count','xe-stranded-null-timeouts','xe-fw-underflow','xe-fw-leakdrops','xe-rcs-q-past-tail')
    result=sp.check_output(['/usr/sbin/ioreg','-r','-c','IntelAccelerator','-w','0'],text=True)
    stats={k:int(re.search('"'+k+r'"\s*=\s*(\d+)',result)[1]) for k in keys}
    print(time.strftime('%F %T'),temp,stats,flush=True)
    assert not any(stats[k] for k in keys[:-1]) and temp < 95
    return temp
import hashlib
os.chdir(Path(__file__).resolve().parents[1])
old=Path('/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib')
import sys
root=next(Path('..').glob('46-*'))
libs={'430':old,'4301':Path('日用候选/libv9mtlinitfix.dylib'),'431':root/'候选/metal-v431/libv9mtlinitfix.dylib','432':Path('候选/libv9mtlinitfix.dylib')}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(old)=='7ad324a68052e4b9a95c3e530dbdd8e456c26073e1550136f79859a5b5ac7557'
assert sha(libs['431'])=='ed67a032f6eeb26466fc7021f6a9afbe6441e41265823cffff14fdd771de1316'
group=sys.argv[1]
folder=Path('证据',group)
folder.mkdir()
def run(tag,exe,v,args=[],opt=False):
    path=(Path('诊断','stamp'+v,'trace.dylib') if exe in ('stamp','timeline') else Path('诊断',v,'trace.dylib') if exe=='profile' else libs[v]).resolve()
    print(tag,v,exe,args,int(opt),sha(path),flush=True)
    for _ in range(20):
        if snapshot()<=87:break
        time.sleep(1)
    else:raise RuntimeError('warm')
    env={k:w for k,w in os.environ.items() if not k.startswith(('V9MTL_','DYLD_', 'K3502ZA_QUEUE_'))}
    env.update(V9MTL_INITFIX_LOG='1',V9MTL_INITFIX_DISABLE='1',V9MTL_STATS_PATH=str(path),DYLD_INSERT_LIBRARIES=str(path))
    env['V9MTL_V'+v+'_FORCE']='1'
    if opt:env['V9MTL_RESOLVE_HEAP']='1'
    p=sp.run([str(Path('工具',exe).resolve()),*args],capture_output=True,env=env,text=True,timeout=33)
    (folder/(tag+'.log')).write_text(p.stdout+p.stderr)
    print(p.returncode,p.stdout.splitlines()[-1:] or p.stderr[:240],flush=True)
    assert p.returncode==0 and re.findall(r'v9mtlinitfix (v[0-9.]+):[^ ]+ pid=\d+\] installed hooks',p.stderr)==[('v4.30.1' if v=='4301' else 'v4.'+v[1:])]
    if exe in ('mixed','profile','stamp'):
        assert all(x+'=0' in p.stdout for x in ('errors','wrong','oom','tmo','active','pending'))
    time.sleep(0.65)
    snapshot()
def pairs(exe,versions,count,args=[],opt=False):
    for i in range(count):
        for v in (versions if i%2==0 else versions[::-1]):
            run(f'{exe}-{v}-{i}',exe,v,args,opt)
if group=="storage":run("storage","storage","431")
if group=='diag':pairs('profile',['430','431'],6,['8','180'])
elif group=='diag2':pairs('profile',['431','432'],6,['8','180'])
elif group=='ab':pairs('mixed',['430','431','432'],6,['8','180'])
elif group=='pace':pairs('paced',['430','432'],4,['pace120'])
elif group in ("heap","reuse","finalheap"):
    for v in ('431','432'):
        run('colors-'+v,'colors',v,[],True)
        run('batch-'+v,'batch',v,[],True)
    pairs('alloc',['431','432'],4,[],True)
    run('base','alloc','430')
    run('off','alloc','432')
elif group=='stress':
    run('pressure','pressure','432',[],True)
    run('batch','batch','432',[],True)
    for q in ('1','4','8'):
        for v in ('430','432','432','430'):
            i=len(list(folder.glob('mixed-'+q+'-'+v+'*')))
            run('mixed-'+q+'-'+v+'-'+str(i),'mixed',v,[q,'120'])
        run('opt-'+q,'mixed','432',[q,'120'],True)
    for i,args in enumerate([[],['--d32s8'],['--d32s8','--parallel'],['--d32s8','--load-pass']]):
        run('depth-'+str(i),'depth','432',args,True)
    run('paced-opt','paced','432',['pace120'],True)
elif group=='long':pairs('timeline',['431','432'],10,['8','384'])
elif group=='timeline':pairs('timeline',['431','432'],5,['8','240'])
elif group=='stamp':pairs('stamp',['431','432'],8,['8','240'])
elif group=='round2':
    for i,order in enumerate(['012','120','201','210','102','021']):
        for v in order:run('mixed-43'+v+'-'+str(i),'mixed','43'+v,['8','240'])
elif group=='minimal':
    for v in ['4301']:
        for exe in ('colors','batch','pressure'):
            run(exe,exe,v,[],True)
        run('off','alloc',v)
        run('depth','depth',v,['--d32s8','--parallel'],True)
        run('opt','mixed',v,['8','180'],True)
    pairs('alloc',['431','4301'],4,[],True)
    pairs('mixed',['430','4301'],6,['8','180'])
    pairs('paced',['430','4301'],4,['pace120'])
elif group=='render':pairs('render',['430','432'],4,['render_enc'])
print('PASS',flush=True)
