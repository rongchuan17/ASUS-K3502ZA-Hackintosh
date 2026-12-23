import os,re,time,sys,subprocess as sp,hashlib,json,struct,shutil,itertools,signal
from pathlib import Path
os.chdir(Path(__file__).resolve().parents[1])
name=sys.argv[1]
assert name.isalnum()
P=Path('证据',name);P.mkdir()
base=Path('/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib')
cand=(next(Path('..').glob('47-*'))/'日用候选/libv9mtlinitfix.dylib').resolve()
libs={'A':base,'B':cand,'C':cand}
expected={base:'7ad324a68052e4b9a95c3e530dbdd8e456c26073e1550136f79859a5b5ac7557',cand:'7bc504ddf6778265f0e5cd0f2115c3b11fdcc97663e21a342b08e95cd7f1d787'}
def identity():
    for p,h in expected.items():
        assert hashlib.sha256(p.read_bytes()).hexdigest()==h
        sp.run(['codesign','--verify','--strict',p],check=True)
        print(p,h)
    mod=next(x for x in sp.check_output(['/usr/bin/kmutil','showloaded','--list-only'],text=True).splitlines() if 'NootedGreen' in x)
    print(mod)
    print(sp.check_output(['/usr/sbin/sysctl','kern.bootsessionuuid','kern.boottime'],text=True))
    assert '3AEE3F1E-4F2F-3C7C-8DD5-523DC3D61084' in mod
def env(v):
    e={k:w for k,w in os.environ.items() if not k.startswith(('V9MTL_','DYLD_','K3502ZA_QUEUE_','V9DEPTH_','V9CLEARFIX_'))}
    e.update(V9MTL_INITFIX_LOG='1',V9MTL_INITFIX_DISABLE='1',V9MTL_STATS_PATH=str(libs[v]),DYLD_INSERT_LIBRARIES=str(libs[v]))
    e['V9MTL_V430_FORCE' if v=='A' else 'V9MTL_V4301_FORCE']='1'
    if v=='C':e['V9MTL_RESOLVE_HEAP']='1'
    return e
def hooks(v,path):
    ids=re.findall(r'v9mtlinitfix (v[0-9.]+):[^ ]+ pid=\d+\] installed hooks',path.read_text())
    assert ids==[('v4.30' if v=='A' else 'v4.30.1')],(ids,path)
def now():return time.strftime('%F %T')
def ns():return time.clock_gettime_ns(time.CLOCK_MONOTONIC_RAW)
start=time.monotonic()
sensors=(P/'thermal.jsonl').open('w',buffering=1)
records=(P/'runs.jsonl').open('w',buffering=1)
kids={}
lastIO=0
def observe(label,full=False):
    global lastIO
    data=sp.check_output(['/usr/sbin/sysctl','-b','debug.xepm.sensors'],timeout=5)
    t=struct.unpack_from('<4I',data)[3]
    x=dict(wall=now(),s=round(time.monotonic()-start,4),temp=t,task=label)
    if full or time.monotonic()-lastIO>=12:
        out=sp.check_output(['/usr/sbin/ioreg','-r','-c','IntelAccelerator','-w','0'],text=True,timeout=8)
        keys=('xe-rec-resets','xe-wake-timeout-count','xe-stranded-null-timeouts','xe-fw-underflow','xe-fw-leakdrops','xe-stranded-wakes','xe-rcs-q-past-tail')
        x['io']={k:int(re.search('"'+k+r'"\s*=\s*(\d+)',out)[1]) for k in keys}
        lastIO=time.monotonic()
    print(json.dumps(x),file=sensors)
    if 'io' in x:assert not any(x['io'][k] for k in keys[:-1]),x
    assert 0<t<105,x
    return t
def cool(tag):
    t=observe(tag)
    if t<=87:return t
    for _ in range(60):
        time.sleep(1);t=observe('cool')
        if t<=82:return t
    raise RuntimeError('hot')
def memory(v,c,i):
    proc=kids[v]
    proc.stdin.write((c+str(i)+'\n').encode());proc.stdin.flush()
    phase={'R':'free','I':'idle','L':'late','Q':'final'}[c]
    end=time.monotonic()+10
    path=P/('memory-'+v+'.log')
    while time.monotonic()<end:
        if path.exists():
            lines=path.read_bytes()[-1200:].decode().splitlines()
            if lines and lines[-1].startswith(f'MEM seq={i} phase={phase} '):
                row=lines[-1]
                assert int(re.search('footprint=(\\d+)',row)[1])<384*1024*1024,row
                if c=='R' and v=='C' and not any('DRAW ' in s and ' wrong=0' in s for s in lines[-3:]):
                    print('PIXEL ALERT',v,i,lines[-2],flush=True)
                return
        assert proc.poll() is None,(v,c,i,proc.returncode)
        time.sleep(.012)
    raise RuntimeError((v,c,i))
class Thermal(Exception):pass
def job(v,exe,n,tag):
    for attempt in range(3):
        try:return attempt_job(v,exe,n,tag)
        except Thermal:
            print(now(),'thermal stop',tag+v,attempt,flush=True)
            for ext in ('.log','.err','.bin'):
                f=P/(tag+v+ext)
                if f.exists():f.rename(P/(tag+v+'-incomplete'+str(attempt)+ext))
            time.sleep(12)
            cool('recovery')
    raise RuntimeError('repeated thermal stops')
def attempt_job(v,exe,n,tag):
    tag+=v
    txt=P/(tag+'.log');err=P/(tag+'.err');raw=P/(tag+'.bin')
    assert not txt.exists()
    temp=cool(tag)
    e=env(v);e['OUTFILE']=str(raw.resolve())
    assert hashlib.sha256(libs[v].read_bytes()).hexdigest()==expected[libs[v]]
    wall=now();s=time.monotonic()
    with txt.open('wb') as log,err.open('wb') as diag:
        p=sp.Popen([str((Path('工具')/exe).resolve()),'8' if exe=='eight' else 'pace120',str(n)],env=e,stdout=log,stderr=diag)
        try:
            while p.poll() is None:
                try:p.wait(timeout=.55)
                except sp.TimeoutExpired:
                    if observe(tag)>=95:raise Thermal(tag)
                    if time.monotonic()-s>45:raise TimeoutError(tag)
        finally:
            if p.poll() is None:p.terminate();p.wait(timeout=5)
    elapsed=time.monotonic()-s
    post=observe(tag)
    line=txt.read_text().strip()
    print(now(),tag,round(elapsed,2),temp,post,p.returncode,line.replace('\n',' '),flush=True)
    assert p.returncode==0,(tag,err.read_text()[-500:])
    hooks(v,err)
    vals={k:float(a) for k,a in re.findall(r'(\w+)=([0-9.]+)',line)}
    if exe=='eight':
        assert vals['checked']==n*16 and vals['handoffs']==n*16
        assert not any(vals[k] for k in ('errors','wrong','ptmo','tmo','oom','active','pending'))
        assert raw.stat().st_size==48*8*n
    else:assert vals['frames']==n and raw.stat().st_size==16*n
    print(json.dumps(dict(tag=tag,v=v,exe=exe,n=n,pid=p.pid,wall=wall,begin=s-start,elapsed=elapsed,temp=temp,post=post,vals=vals)),file=records)
    time.sleep(.28)
orders=['ABC','CBA','BCA','ACB','CAB','BAC']
def main():
    identity()
    print(now(),'START',name,flush=True)
    observe('pre',True)
    for v in 'ABC':
        with (P/('memory-'+v+'.log')).open('wb') as log,(P/('memory-'+v+'.err')).open('wb') as err:
            kids[v]=sp.Popen([str(Path('工具/memory').resolve())],stdin=sp.PIPE,stdout=log,stderr=err,env=env(v))
        memory(v,'L',-1);hooks(v,P/('memory-'+v+'.err'))
    epoch=time.monotonic()
    seq=0
    small=name.startswith('pilot')
    for i in range(1 if small else 12):
        assert shutil.disk_usage('.').free>1.5e9
        pref=f'b{i:02d}-'
        print(now(),'BLOCK',i,'seconds',round(time.monotonic()-epoch),flush=True)
        for v in 'ABC':memory(v,'L',seq)
        for j in range(2 if small else 15):
            cool('mem')
            for v in orders[seq%6]:memory(v,'R',seq)
            time.sleep(2.45)
            for v in 'ABC':memory(v,'I',seq)
            seq+=1
        print(now(),'memory cycles',seq,flush=True)
        for j in range(1 if small else 3):
            for v in orders[(i+2*j)%6]:job(v,'eight',120,pref+'cold'+str(j))
        for v in orders[i%6]:job(v,'frames',120 if small else 1200,pref+'fps')
        j=0
        while j==0 or (not small and time.monotonic()<epoch+150*(i+1)-(0 if i==11 else 6)):
            for v in orders[(i+j)%6]:job(v,'eight',300 if small else 2048,pref+f'hot{j:02d}')
            j+=1
        observe(pref+'end',True)
    for v in 'ABC':
        memory(v,'Q',seq);assert kids[v].wait(timeout=10)==0
    observe('end',True)
    identity()
    print(now(),'PASS',seq,round(time.monotonic()-epoch,2),flush=True)
try:main()
finally:
    for p in kids.values():
        if p.poll() is None:
            p.stdin.close()
            try:p.wait(timeout=5)
            except sp.TimeoutExpired:p.terminate();p.wait(timeout=5)
