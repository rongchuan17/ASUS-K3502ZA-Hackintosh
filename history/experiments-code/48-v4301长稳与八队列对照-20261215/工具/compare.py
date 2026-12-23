"""Read the completed jobs only. No calls to Metal or the driver."""
from pathlib import Path
import csv,struct,json,math,statistics
root=Path(__file__).resolve().parents[1]
p=root/'证据/soak'
o=root/'分析'
runs=[json.loads(s) for s in (p/'runs.jsonl').read_text().splitlines()]
eight={r['tag']:r for r in runs if r['exe']=='eight'}
assert len(eight)==sum(r['exe']=='eight' for r in runs)
labels='ABC'
matched=set.intersection(*[{t[:-1] for t in eight if t.endswith(v)} for v in labels])
assert len(matched)==9 and set(eight)-{t+v for t in matched for v in labels}=={'b01-hot00C'}
def write(name,rows):
    with (o/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
def pct(x,q):return sorted(x)[math.ceil(q*len(x)/100)-1]/1e6
def info(x):
    return dict(n=len(x),p50=pct(x,50),p99=pct(x,99),p999=pct(x,99.9),maximum=max(x)/1e6,gt833=sum(y>8333333 for y in x),gt1667=sum(y>16666667 for y in x),ge50=sum(y>=50000000 for y in x))
summ=[];peak=[];slow=[];cadence=[]
for v in labels:
    for same in (True,False):
        tags=[t for t in eight if t[-1]==v and (not same or t[:-1] in matched)]
        rtimes=[];ctimes=[];step=[];remaining=[];load=0;gap=[];warm=[];startup=[];warmgap=[];warmcommits=[]
        for t in tags:
            r=eight[t];n=r['n']
            assert r['v']==v and n==(120 if 'cold' in t else 2048) and r['vals']['queues']==8
            load+=r['vals']['elapsed_ms']/1000
            rows=list(struct.iter_unpack('<6Q',(p/(t+'.bin')).read_bytes()))
            assert len(rows)==8*n
            for iq in range(8):
                lane=rows[iq*n:(iq+1)*n]
                for i,(a,b,c,d,gs,ge) in enumerate(lane):
                    assert a<=b<=c<=d
                    if not same and not a<=gs<=ge:print("GPU clock order",t,iq,i,gs-a,ge-gs)
                    rtimes.append(b-a);ctimes.append(d-c)
                    gap.append(c-b)
                    if i>=3:
                        warmgap.append(c-b);warmcommits.extend([b-a,d-c])
                    if i+1<n:
                        z=lane[i+1][0]
                        assert z>=d
                        step.append(z-a);remaining.append(z-d)
                        (warm if i>=3 else startup).append(z-a)
                        if not same and z-a>=50000000:
                            slow.append(dict(v=v,tag=t,queue=iq,k=i,start_ns=a,end_ns=z,start_to_start_ms=(z-a)/1e6,render_commit_ms=(b-a)/1e6,encode_gap_ms=(c-b)/1e6,compute_commit_ms=(d-c)/1e6,after_return_ms=(z-d)/1e6))
                    if not same and max(b-a,d-c)>8333333:
                        assert a<=gs<=ge
                        x=min(max(gs,c),d);y=min(max(ge,c),d)
                        peak.append(dict(v=v,tag=t,queue=iq,k=i,render_ms=(b-a)/1e6,compute_ms=(d-c)/1e6,compute_pre_gpu_ms=(x-c)/1e6,compute_overlap_ms=(y-x)/1e6,compute_post_gpu_ms=(d-y)/1e6))
        assert len(step)==len(ctimes)-8*len(tags)
        for key,data in [('commit',rtimes+ctimes),('render',rtimes),('compute',ctimes),('start_to_start',step),('after_return',remaining),('encode_gap',gap),('first3',startup),('after3',warm),('encode_gap_after3',warmgap),('commit_after3',warmcommits)]:
            summ.append(dict(v=v,scope='matched' if same else 'completed',metric=key,jobs=len(tags),load_s=round(load,6),pairs_per_s=round(len(ctimes)/load,2),**info(data)))
            if key=='commit' or key=='start_to_start':print(summ[-1])
    for r in runs:
        if r['v']!=v or r['exe']!='frames':continue
        n=r['n'];t=r['tag']
        raw=struct.unpack('<%dQ'%(2*n),(p/(t+'.bin')).read_bytes())
        for k,(w,dt) in enumerate(zip(raw[:n],raw[n:])):
            assert dt>=w
            if dt>16666667:cadence.append(dict(v=v,tag=t,frame_1based=k+1,interval_ms=dt/1e6,work_ms=w/1e6,outside_work_ms=(dt-w)/1e6))
write('compare',summ)
write('slow-commits',sorted(peak,key=lambda a:-max(a['render_ms'],a['compute_ms'])))
write('slow-frames',cadence)
groups=[]
for row in sorted(slow,key=lambda x:x['start_ns']):
    if not groups or groups[-1]['tag']!=row['tag'] or groups[-1]['end_ns']<=row['start_ns']:
        groups.append(dict(v=row['v'],tag=row['tag'],group=len(groups)+1,start_ns=row['start_ns'],end_ns=row['end_ns'],n=0,max_ms=0,max_after_ms=0,min_after_ms=1e6))
    g=groups[-1]
    g['n']+=1;g['end_ns']=max(g['end_ns'],row['end_ns'])
    g['max_ms']=max(g['max_ms'],row['start_to_start_ms'])
    g['max_after_ms']=max(g['max_after_ms'],row['after_return_ms'])
    g['min_after_ms']=min(g['min_after_ms'],row['after_return_ms'])
    row['group']=g['group']
if slow:
    write('slow-steps',slow);write('overlap',groups)
print(len(slow),'steps >=50ms')
