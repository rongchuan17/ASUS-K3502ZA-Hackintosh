import re,statistics as st
from pathlib import Path
import json,hashlib
old=Path('回退/libv9mtlinitfix-v430.dylib')
new=Path('候选/metal-v431/libv9mtlinitfix.dylib')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
out={}
for name in ('trial','extra','paired'):
    log=Path('证据',name+'.log').read_text()
    assert log.splitlines()[-1]=='PASS'
    assert log.splitlines()[0]=='baseline '+sha(old)+' candidate '+sha(new)
    runs=[x for x in log.splitlines() if x.startswith('v4.')]
    assert [x.split()[0] for x in runs]==re.findall(r'v9mtlinitfix (v[0-9.]+):[^ ]+ pid=\d+\] installed hooks',log)
    assert len(runs)=={'trial':18,'extra':16,'paired':16}[name]
    print(name,len(runs),'versions verified')
    out[name]={}
    for v in ('v4.30','v4.31'):
        samples=[]
        for line in runs:
            if not line.startswith(v):continue
            assert line.split()[1]=='0'
            pairs={k:float(val) for k,val in re.findall(r'(\w+)=([0-9.]+)',line)}
            samples.append(pairs)
        out[name][v]=samples
        if name=='trial':
            m=[r for r in samples if 'queues'in r]
            assert all(not sum(r[f] for f in ('errors','wrong','oom','tmo','active','pending')) and r['checked']==r['handoffs']==r['samples']*2 for r in m)
            print(v,'cb',sum(r['checked'] for r in m),'max ms',max(r['max'] for r in m),'hits',sum(r.get('hits',0) for r in samples),'interval99 median ms',st.median(r['interval_p99_ms'] for r in samples if 'hits'in r))
        else:
            if name=='extra':assert sum(r.get('good',0) for r in samples)==4096 and log.count('result=PASS')==8
            for key in ('p50_ns','p99_ns','enc_cpu_ns'):
                vals=[x[key] for x in samples if key in x]
                print(v,key,st.median(vals),min(vals),max(vals))
Path('证据/results.json').write_text(json.dumps(out,indent=2))
