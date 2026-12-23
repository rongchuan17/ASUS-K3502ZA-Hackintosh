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
new=Path('候选/metal-v431/libv9mtlinitfix.dylib').resolve()
def hashfile(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert hashfile(old)==hashfile(Path('回退/libv9mtlinitfix-v430.dylib'))=='7ad324a68052e4b9a95c3e530dbdd8e456c26073e1550136f79859a5b5ac7557'
expected=hashfile(new)
print('baseline',hashfile(old),'candidate',expected)
def run(v,exe,args,on=False):
    for _ in range(18):
        if snapshot()<=88:break
        time.sleep(1)
    else:raise RuntimeError('warm')
    assert hashfile(new)==expected and hashfile(old)==hashfile(Path('回退/libv9mtlinitfix-v430.dylib'))
    env={k:w for k,w in os.environ.items() if not k.startswith(('V9MTL_','DYLD_', 'K3502ZA_QUEUE_'))}
    env['V9MTL_INITFIX_LOG']='1'
    if v=='v4.31':
        env.update(V9MTL_V431_FORCE='1',V9MTL_INITFIX_DISABLE='1',V9MTL_STATS_PATH=str(new),DYLD_INSERT_LIBRARIES=str(new))
    else:
        env.update(V9MTL_V430_FORCE='1',V9MTL_INITFIX_DISABLE='1',V9MTL_STATS_PATH=str(old),DYLD_INSERT_LIBRARIES=str(old))
    print('resolve_heap',int(on))
    if on:env['V9MTL_RESOLVE_HEAP']='1'
    p=sp.run([str(Path('工具',exe).resolve()),*args],capture_output=True,env=env,text=True,timeout=20)
    print(v,p.returncode,p.stdout,p.stderr[:750],flush=True)
    assert p.returncode in (0,13) and re.findall(r'v9mtlinitfix (v[0-9.]+):[^ ]+ pid=\d+\] installed hooks',p.stderr)==[v]
    time.sleep(1.1)
    snapshot()
    return p.returncode==0 and 'wrongSingle=0 wrongMulti=0 exclusions=6' in p.stdout
for v,on in [('v4.30',False),('v4.31',False),('v4.31',True)]:
    ok=run(v,'colors',[],on)
    print('pixels',v,on,ok)
    if on:assert ok
print('PASS opt-in')
