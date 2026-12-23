from pathlib import Path
import os,hashlib,re,subprocess as sp,sys,json,time,struct
os.chdir(Path(__file__).resolve().parents[1])
name=sys.argv[1];assert name.isalnum()
P=Path('证据',name);P.mkdir()
base=Path('/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib')
cand=(next(Path('..').glob('47-*'))/'日用候选/libv9mtlinitfix.dylib').resolve()
assert hashlib.sha256(base.read_bytes()).hexdigest()=='7ad324a68052e4b9a95c3e530dbdd8e456c26073e1550136f79859a5b5ac7557'
assert hashlib.sha256(cand.read_bytes()).hexdigest()=='7bc504ddf6778265f0e5cd0f2115c3b11fdcc97663e21a342b08e95cd7f1d787'
exe=Path('工具/alloc_only').resolve()
kids={}
def now():return time.strftime('%F %T')
def send(v,c,i):
    proc=kids[v];proc.stdin.write((c+str(i)+'\n').encode());proc.stdin.flush()
    phase={'R':'free','I':'idle','L':'late','Q':'final'}[c]
    stop=time.monotonic()+8
    path=P/f'{v}.log'
    while time.monotonic()<stop:
        with path.open('rb') as f:
            f.seek(max(0,os.fstat(f.fileno()).st_size-512))
            ls=f.read().splitlines()
        if ls and ls[-1].startswith(f'MEM seq={i} phase={phase} '.encode()):
            row=ls[-1].decode()
            assert int(re.search('footprint=(\\d+)',row)[1])<150*1024**2,row
            return
        assert proc.poll() is None,(v,c,i,proc.returncode)
        time.sleep(.012)
    raise RuntimeError((v,c,i))
def boot():
    t=sp.check_output(['/usr/sbin/sysctl','-n','kern.bootsessionuuid'],text=True).strip()
    assert t=='A7CCA650-C53C-46AA-BCD0-F28440487E12'
    print(now(),t,flush=True)
def monitor(i):
    for n in range(61):
        temp=struct.unpack_from('<4I',sp.check_output(['/usr/sbin/sysctl','-b','debug.xepm.sensors'],timeout=5))[3]
        if 0<temp<=85:break
        print(now(),'idle cooling',temp,flush=True)
        time.sleep(1)
    else:raise RuntimeError('hot')
    text=sp.check_output(['/usr/sbin/ioreg','-r','-c','IntelAccelerator','-w','0'],text=True,timeout=10)
    prev={'xe-wake-timeout-count':2,'xe-rec-resets':1,'xe-stranded-null-timeouts':1,'xe-fw-underflow':0,'xe-fw-leakdrops':0,'xe-stranded-wakes':0}
    vals={k:int(re.search('"'+k+r'"\s*=\s*(\d+)',text)[1]) for k in [*prev,'xe-rcs-q-nonempty-calls','xe-rcs-q-past-tail']}
    print(now(),i,temp,vals,flush=True)
    assert all(vals[k]==prev[k] for k in prev),vals
def inspect(v,seq):
    proc=kids[v];assert proc.poll() is None
    with (P/f'scan-{seq}-{v}.txt').open('x') as f:
        for cmd in [['/usr/bin/leaks','--noContent','--nostacks','--groupByType'],['/usr/bin/vmmap','-summary','-wide']]:
            x=sp.run([*cmd,str(proc.pid)],text=True,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=35)
            print(now(),cmd[0],x.returncode,file=f)
            lines=x.stdout.splitlines()
            if 'vmmap' in cmd[0] and any('REGION TYPE' in a for a in lines):
                lines=lines[next(i for i,a in enumerate(lines) if 'REGION TYPE' in a):]
            print('\n'.join(lines[:90]),file=f)
            print(v,seq,*[a for a in lines if 'leaks for' in a or 'nodes malloced' in a],flush=True)
def worker(v):
    e={k:w for k,w in os.environ.items() if not k.startswith(('V9MTL_','DYLD_','K3502ZA_QUEUE_','V9DEPTH_','V9CLEARFIX_','BUFFER_CONTROL'))}
    e['V9MTL_INITFIX_LOG']='1';e['V9MTL_INITFIX_DISABLE']='1'
    old=v in 'AD'
    e['DYLD_INSERT_LIBRARIES']=str(base if old else cand)
    e['V9MTL_V430_FORCE' if old else 'V9MTL_V4301_FORCE']='1'
    if v in 'CE':e['V9MTL_RESOLVE_HEAP']='1'
    if v in 'DE':e['BUFFER_CONTROL']='1'
    with (P/f'{v}.log').open('xb') as o,(P/f'{v}.err').open('xb') as err:
        kids[v]=sp.Popen([str(exe)],env=e,stdin=sp.PIPE,stdout=o,stderr=err)
    send(v,'L',-1)
    found=re.findall(r'v9mtlinitfix (v[.0-9]+):[^ ]+ pid=(\d+)\] installed hooks',(P/f'{v}.err').read_text())
    print(now(),v,found)
    assert found==[('v4.30' if old else 'v4.30.1',str(kids[v].pid))]
def main():
    boot();monitor(-1)
    for v in 'ABCDE':worker(v)
    start=time.monotonic()
    orders=['ABC','CBA','BCA','ACB','CAB','BAC']
    for i in range(300):
        monitor(i)
        for v in orders[i%6]+('DE' if i<48 else ''):send(v,'R',i)
        time.sleep(2.65)
        for v in 'ABCDE':send(v,'I',i)
        if i in (23,149,299):
            for v in 'ABCDE':inspect(v,i+1)
        for v in 'ABCDE':send(v,'L',i)
        time.sleep(max(0,min(4,start+6*(i+1)-time.monotonic())))
    monitor(300);boot()
    for v in 'ABCDE':
        send(v,'Q',300);assert kids[v].wait(timeout=10)==0
    print(now(),'PASS',time.monotonic()-start)
try:main()
finally:
    for p in kids.values():
        if p.poll() is None:
            p.stdin.close()
            try:p.wait(timeout=5)
            except sp.TimeoutExpired:p.terminate();p.wait(timeout=5)
