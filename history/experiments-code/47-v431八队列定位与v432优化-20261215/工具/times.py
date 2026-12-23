from pathlib import Path
import statistics as st,sys
for spec in sys.argv[1:]:
 for v in ('431','432'):
    samples=[]
    flawed=0
    allrows=0
    for f in sorted(Path('证据',spec).glob('timeline-'+v+'-*.log')):
        d={}
        s=f.read_text()
        assert 'errors=0 wrong=0' in s and 'oom=0 tmo=0 active=0 pending=0' in s
        for line in s.splitlines():
            if not line.startswith('T '):continue
            q,k,start,end,cpu,*t=map(int,line.split()[1:])
            if k%2==0:
                d[q,k]=[start,*t[-2:],t[-3]]
                continue
            allrows+=1
            a,gs,ge,done=d[q,k-1]
            if not a<=gs<=ge<=done:
                flawed+=1
                continue
            def bound(x):return min(max(x,start),end)
            timing=[start,bound(gs),bound(ge),bound(done),end]
            segments=[(b-a)/1e6 for a,b in zip(timing,timing[1:])]
            samples.append(((end-start)/1e6,*segments,cpu/1e6,f.name,q,k))
    slow=[r for r in samples if r[0]>1000/120]
    print(spec,v,'pairs',allrows,'rejected',flawed,'slow',len(slow))
    if slow:
        print('wall,preGPU,GPU,callback,rest,cpu medians ms',*[round(st.median(x[i] for x in slow),5) for i in range(6)])
        print('fraction of total wall %',*[round(100*sum(x[i] for x in slow)/sum(x[0] for x in slow),3) for i in (1,2,3,4)])
        for x in sorted(slow,reverse=True)[:5]:print(*x)
