"""Summarize the two streams independently. No completion inferred from submits."""
import datetime as dt,json,sys,re
from pathlib import Path
from capture import decode,KEYS,COUNTERS
d=Path(sys.argv[1])
out={}
for name,k in [('root','root'),('counters','xe')]:
    data=[json.loads(l) for l in (d/(name+'.jsonl')).read_text().splitlines()]
    def seconds(a,b):return (dt.datetime.fromisoformat(b)-dt.datetime.fromisoformat(a)).total_seconds()
    good=[r for r in data if not r['errors'] and set(r[k])==set(KEYS if k=='root' else COUNTERS)]
    if not good:raise RuntimeError(name+' no usable samples')
    s=out[name]=dict(start=good[0]['at'],end=good[-1]['end'],rows=len(good),bad=len(data)-len(good),
        max_query_s=max(seconds(r['at'],r['end']) for r in data),
        max_gap_s=max([seconds(a['end'],b['end']) for a,b in zip(good,good[1:])] or [0]))
    if name=='root':
        for key in KEYS:
            v=[]
            for f in sorted(d.glob('*-'+key+'.bin')):
                a=decode(key,f.read_bytes())
                if json.loads(f.with_suffix('.json').read_text())!=json.loads(json.dumps(a)):
                    raise ValueError(f)
                v.append((f.name,a['next'],len(a['records']),a.get('unpublished',[])))
            s[key]=v
    else:
        s['changes']={}
        for key in COUNTERS:
            vals=[(r['at'],r['end'],r[k][key]) for r in good]
            if key.startswith('perf-rb-submits-'):
                changes=[b for a,b in zip(vals,vals[1:]) if b[2]!=a[2]]
                s[key]=dict(first=vals[0][2],last=vals[-1][2],delta=vals[-1][2]-vals[0][2],
                            changed=[changes[0][1],changes[-1][1]] if changes else [],decreases=sum(b[2]<a[2] for a,b in zip(vals,vals[1:])))
            elif not key.startswith('gt-'):
                changes=[b for a,b in zip(vals,vals[1:]) if b[2]!=a[2]]
                if changes:s['changes'][key]=[vals[0]]+changes
        s['initial']=good[0][k]
        s['last']=good[-1][k]
log=d/'gpu.log'
if log.exists():
    lines=log.read_text().splitlines()
    out['log']={key:sum(key.lower() in l.lower() for l in lines)
                for key in ['GPURestartBegin','GPURestartEnd','GPURestartSkipped','no channel associated','initial wait for 1 second','synchronize timed out','Signaling hardware error']}
    out['waits']=[(l[:23],int(m[1]),int(m[2])) for l in lines if (m:=re.search(r'initial wait for 1 second.*stamp (\d+) \(gpu_stamp=(\d+)\)',l))]
print(json.dumps(out,indent=2))
