import statistics as st,collections,sys,re
from pathlib import Path
def median(xs):return round(st.median(xs),4)
for name in sys.argv[1:]:
    d=Path('证据')/name
    assert (d.with_suffix('.txt')).read_text().splitlines()[-1]=='PASS'
    for v in ['430','431','432']:
        readings=[]
        tails=[]
        for f in sorted(d.glob(f'*-{v}-*.log')):
            text=f.read_text()
            summary=next(x for x in text.splitlines() if x.startswith('MIXED'))
            a={k:float(val) for k,val in re.findall(r'(\w+)=([0-9.]+)',summary)}
            assert all(a[k]==0 for k in ('errors','wrong','oom','tmo','active','pending'))
            assert a['samples']*2==a['checked']==a['handoffs']
            readings.append(a)
            if 'profile' not in f.name:continue
            rows=[x for x in text.splitlines() if x.startswith('T ')]
            assert len(rows)==a['checked']
            for x in rows:
                q,k,start,end,cpu,*t=map(int,x.split()[1:])
                wakes=t.pop()
                timings=[start]+t+[end]
                assert timings==sorted(timings)
                p=[(y-x)/1e6 for x,y in zip(timings,timings[1:])]
                phase=['entry','setup','pacing','ticket','split','initial','native','exit'][p.index(max(p))]
                tails.append(((end-start)/1e6,phase,'C' if k%2 else 'R',cpu/1e6,wakes,f.name,q,k,max(p)))
        if not readings:continue
        print(name,v,len(readings),'checked',int(sum(x['checked'] for x in readings)),*[f'{k}={median(x[k] for x in readings)}' for k in ('p50','p99','max','rate')],'worst',max(x['max'] for x in readings))
        if tails:
            print('sleeps',sum(r[4] for r in tails),'extra',sum(max(r[4]-1,0) for r in tails),'over8.33',collections.Counter((r[1],r[2]) for r in tails if r[0]>8.333333))
            for row in sorted(tails,reverse=True)[:5]:print(*row)
