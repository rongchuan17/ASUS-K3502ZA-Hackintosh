import json,math,statistics as st
from pathlib import Path
ev=Path(__file__).resolve().parents[1]/'证据'
groups=[];copies={0:[],4:[]}
for row in (ev/'lanes.csv').read_text().splitlines():
    if row.startswith('ROUND '):groups.append((int(row.split()[1]),[]))
    if row.startswith('C,'):
        _,i,off,t,g,err=row.split(',')
        assert int(err)==0
        if int(i)>=2:copies[int(off)].append([float(t),float(g)])
    if row.startswith('F,'):
        _,q,*f=row.split(',')
        assert groups[-1][0]==int(q)
        a,b,c,d,e,z=map(float,f)
        groups[-1][1].append([z-a,b-a,c-b,d-c,e-d,z-e,d-a])
def quant(l,p):
    return round(sorted(l)[math.floor(p*len(l))],4)
def summary(rows):
    tail=[r for r in rows if r[0]>16.67]
    return dict(n=len(rows),over16=len(tail),over50=sum(r[0]>50 for r in rows),over80=sum(r[0]>80 for r in rows),
        non_monotonic=[sum(r[i]<0 for r in rows) for i in range(1,6)],
        p50_p95_p99={k:[quant(data,p) for p in (.5,.95,.99)] for k,data in zip(['total','encode','commit','after_commit_to_gpu','gpu','gpu_end_to_return','begin_to_gpu'],zip(*rows))},
        long_dominant=[sum(r.index(max(r[1:6]),1,6)==i for r in tail) for i in range(1,6)],
        long_post_commit_gt_half=sum(r[3]>.5*r[0] for r in tail),long_sample_max=max(rows))
result={'rounds':[{q:summary(data)} for q,data in groups],'combined':{q:summary([row for n,group in groups if n==q for row in group]) for q in (1,4,8)},'copy':{k:{'n':len(v),'wall_gpu_median':[st.median(col) for col in zip(*v)],'wall_gpu_p95':[quant(col,.95) for col in zip(*v)]} for k,v in copies.items()}}
print(json.dumps(result,indent=2))
