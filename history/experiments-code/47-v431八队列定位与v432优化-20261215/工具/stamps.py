import statistics as st,collections,re
from pathlib import Path
assert Path('证据/stamp.txt').read_text().strip().endswith('PASS')
for v in ('431','432'):
    rows=[]
    for f in sorted(Path('证据/stamp').glob('stamp-'+v+'-*.log')):
        stamps={}
        text=f.read_text()
        for x in text.splitlines():
            if not x.startswith('T '):continue
            q,k,start,end,cpu,*t=map(int,x.split()[1:])
            ticket,stamp=t[-2:]
            assert ticket and stamp and (q,k) not in stamps
            stamps[q,k]=stamp
            durations=[start]+t[:7]+[end]
            assert durations==sorted(durations)
            part=[(b-a)/1e6 for a,b in zip(durations,durations[1:])]
            phase=['entry','setup','pacing','ticket','split','initial','native','exit'][part.index(max(part))]
            s=t[3];e=t[4]
            cb=stamps[q,k-1] if k%2 else 0
            delay=max(0,min(cb,e)-s)/1e6
            rows.append(((end-start)/1e6,phase,'C' if k%2 else 'R',delay,part[4]-delay,cpu/1e6,t[7],f.name,q,k))
        assert len(stamps)==3840 and 'checked=3840 errors=0 wrong=0' in text and 'oom=0 tmo=0 active=0 pending=0' in text
    assert len(rows)==30720
    print(v,len(rows),'sleeps',sum(x[6] for x in rows),'repeat',sum(max(0,x[6]-1) for x in rows))
    slow=[r for r in rows if r[0]>1000/120]
    print('slow',len(slow),collections.Counter((r[1],r[2]) for r in slow))
    subset=[r for r in slow if r[1:3]==('split','C')]
    print('before/total ratio',sum(r[3] for r in subset)/sum(r[0] for r in subset),'slow median ms wall / before / after / CPU',*[st.median(r[i] for r in subset) for i in (0,3,4,5)])
    print('wall,phase,engine,before,after,cpu,sleeps,file,q,k')
    for r in sorted(rows,reverse=True)[:5]:print(*r)
