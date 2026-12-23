import re,hashlib,statistics as st
from pathlib import Path
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
files={'430':Path('/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib'),'431':next(Path('..').glob('46-*'))/'候选/metal-v431/libv9mtlinitfix.dylib','432':Path('候选/libv9mtlinitfix.dylib'),'4301':Path('日用候选/libv9mtlinitfix.dylib')}
def vals(line):return {k:float(a) for k,a in re.findall(r'(\w+)=([0-9.]+)',line)}
def med(rows,col):return round(st.median(r[col] for r in rows),5)
temps=[]
sets={}
for name in ['diag','diag2','stamp','timeline','long','ab','round2','reuse','pace','stress','render','minimal']:
    p=Path('证据',name)
    s=p.with_suffix('.txt').read_text()
    assert s.splitlines()[-1]=='PASS'
    temps+=list(map(int,re.findall(r'^2026-\S+ \S+ (\d+) \{',s,re.M)))
    rows=re.findall(r'^(\S+) (43\d+) (\w+) \[.*\] ([01]) (\w{64})$',s,re.M)
    assert len(rows)==len(list(p.glob('*.log')))==s.count("\n0 ["),name
    for tag,v,exe,opt,h in rows:
        f=p/(tag+'.log')
        data=f.read_text()
        version='v4.30.1' if v=='4301' else 'v4.'+v[1:]
        assert re.findall(r'v9mtlinitfix (v[0-9.]+):[^ ]+ pid=\d+\] installed hooks',data)==[version]
        target=Path('诊断',v if exe=='profile' else 'stamp'+v,'trace.dylib') if exe in ('profile','timeline','stamp') else files[v]
        assert sha(target)==h,tag
        if exe in ('mixed','profile','timeline','stamp'):
            r=vals(next(x for x in data.splitlines() if x.startswith('MIXED')))
            assert not sum(r[k] for k in ('errors','wrong','oom','tmo','active','pending')) and r['checked']==r['samples']*2==r['handoffs']
            sets.setdefault((name,v,exe,opt,r['queues']),[]).append(r)
        if exe in ('render','paced'):sets.setdefault((name,v,exe,opt,0),[]).append(vals(data.splitlines()[0]))
        if exe=='depth':assert 'result=PASS' in data and 'good=1024' in data
        if exe=='pressure':assert 'remaining=0' in data and data.count('heaps=96')==4
        if exe=='colors':assert 'pixels=15351768 wrongSingle=0 wrongMulti=0 exclusions=6' in data
        if exe=='batch':assert 'BATCH pixels=19533744 wrong=0' in data
        if exe=='alloc':
            for w in [32,256]:
                r=[vals(x) for x in data.splitlines() if f'w={w} ' in x]
                assert len(r)==6
                sets.setdefault((name,v,exe,opt,w),[]).extend(r)
    print('verified',name,len(rows))
for key,r in sets.items():
    name,v,exe,opt,q=key
    if exe=='alloc':
        cold=[x for x in r if not x['round']]
        hot=[x for x in r if x['round']]
        print(*key,'cold/warm ns',med(cold,'ns_each'),med(hot,'ns_each'),'warm max',max(x['ns_each'] for x in hot),'delta',med(hot,'delta'))
    elif exe=='paced':print(*key,'hits',sum(x['hits'] for x in r),'p99',med(r,'interval_p99_ms'))
    elif exe=='render':print(*key,'p50/p99/cpu ns',*[med(r,x) for x in ('p50_ns','p99_ns','enc_cpu_ns')])
    else: print(*key,'count',int(sum(x['checked'] for x in r)), 'p50 p99 maxMedian worst',med(r,'p50'),med(r,'p99'),med(r,'max'),max(x['max'] for x in r))
print('temps',len(temps),min(temps),max(temps))
