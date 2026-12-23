from pathlib import Path
from statistics import median
import re,hashlib
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
prefix='baseline '+sha('回退/libv9mtlinitfix-v430.dylib')+' candidate '+sha('候选/metal-v431/libv9mtlinitfix.dylib')
temps=[]
for n,cnt in [('resolve',3),('colors',3),('opt',9),('paired',16),('extra',16),('trial',18),('matched',24)]:
    s=Path('证据',n+'.log').read_text()
    assert s.startswith(prefix) and s.splitlines()[-1].startswith('PASS')
    runs=re.findall(r'^(v4.\d+) (\d+) ',s,re.M)
    hooks=re.findall(r'v9mtlinitfix (v[0-9.]+):[^ ]+ pid=\d+\] installed hooks',s)
    assert len(runs)==cnt and hooks==[x[0] for x in runs]
    temps.extend(map(int,re.findall(r'^2026-\S+ \S+ (\d+) \{',s,re.M)))
    assert [x[1] for x in runs]==(['13','13','0'] if n in ['resolve','colors'] else ['0']*cnt)
    print(n,'validated',cnt)
    if n=='resolve':
        counts=list(map(int,re.findall('sample=4 wrong=(\\d+)',s)))
        print('4x wrong',[sum(counts[i:i+8]) for i in (0,8,16)])
        assert len(counts)==24 and sum(counts[16:])==0
    if n=='colors':
        print(*re.findall(r'^on=.*',s,re.M),sep='\n')
        assert 'on=1 frames=216 pixels=15351768 wrongSingle=0 wrongMulti=0 exclusions=6' in s
    if n=='opt':
        assert 'result=PASS' in s
        for w in (32,256):
            for on in (0,1):
                a=re.findall(rf'alloc on={on} w={w} round=[1-5] ns_each=(\d+) delta=(-?\d+) after=(-?\d+)',s)
                assert len(a)==10
                print('allocation',w,on,'ns / delta / after medians',*[median(map(int,x)) for x in zip(*a)])
    if n in ['matched','trial','opt']:
        for v in sorted(set(hooks)):
            rows=[{k:float(val) for k,val in re.findall(r'(\w+)=([0-9.]+)',l)} for l in s.splitlines() if l.startswith(v+' 0 MIXED')]
            assert all(not sum(r[f] for f in ('errors','wrong','oom','tmo','active','pending')) and r['checked']==r['handoffs']==r['samples']*2 for r in rows)
            print(v,'checked',int(sum(r['checked'] for r in rows)))
            for q in (1,4,8):
                rr=[r for r in rows if r['queues']==q]
                assert len(rr)=={'matched':4,'trial':2,'opt':1}[n]
                print('queues',q,'median commit p99 ms',round(median(r['p99'] for r in rr),5),'max ms',max(r['max'] for r in rr))
print('temperature observations',len(temps),min(temps),max(temps))
