"""Analyze only completed jobs. No system or GPU access."""
from pathlib import Path
import time,json,struct,re,csv,statistics as st,sys,math,collections
root=Path(__file__).resolve().parent.parent
name=sys.argv[1] if len(sys.argv)>1 else 'soak'
p=root/'证据'/name
out=root/('分析' if name=='soak' else name+'-analysis')
out.mkdir(exist_ok=True)
version={'A':'v4.30','B':'v4.30.1','C':'v4.30.1 + MSAA'}
def table(fname,rows):
    if not rows:return
    with (out/(fname+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def q(x,n):
    return x[max(0,math.ceil(len(x)*n/100)-1)]
def readlines(f):return [json.loads(l) for l in (p/f).read_text().splitlines() if l.endswith('}')]
runs=readlines('runs.jsonl')
temps=readlines('thermal.jsonl')
def num(s):
    try:return int(s)
    except:return s
def fields(s):return {k:num(x) for k,x in re.findall(r'(\w+)=([^ ]+)',s)}
def verify(v,tag):
    found=re.findall(r'v9mtlinitfix (v[.0-9]+):[^ ]+ pid=(\d+)\] installed hooks',(p/(tag+'.err')).read_text())
    assert len(found)==1 and found[0][0]==version[v].split()[0],(v,tag,found)
    return int(found[0][1])
def desc(x):
    x.sort()
    return dict(n=len(x),p50=q(x,50)/1e6,p95=q(x,95)/1e6,p99=q(x,99)/1e6,p999=q(x,99.9)/1e6,p9999=q(x,99.99)/1e6,maximum=x[-1]/1e6,gt833=sum(t>8333333 for t in x),gt1667=sum(t>16666667 for t in x),gt33=sum(t>33333333 for t in x),ge50=sum(t>=50000000 for t in x),gt50=sum(t>50000000 for t in x))
events=[];detail=[];stats=[];frames=[];paced=[];mem=[];health=[];cycles=[];memsum=[]
for v in 'ABC':
    work=[];dt=[];hits=0
    for r in runs:
        if r['v']!=v:continue
        assert verify(v,r['tag'])==r['pid']
        if r['exe']!='frames':continue
        n=r['n'];raw=(p/(r['tag']+'.bin')).read_bytes()
        w,d=struct.unpack('<'+'Q'*(2*n),raw)[:n],struct.unpack('<'+'Q'*(2*n),raw)[n:]
        h=sum(x<=8333333 and y<=10533333 for x,y in zip(w,d))
        assert h==r['vals']['hits']
        hits+=h;work.extend(w);dt.extend(d)
        frames.append(dict(v=v,tag=r['tag'],wall=r['wall'],hits=h,work99=q(sorted(w),99)/1e6,**desc(list(d))))
    if dt:paced.append(dict(v=v,hits=hits,pct=hits/len(dt)*100,work99=q(sorted(work),99)/1e6,workMax=max(work)/1e6,**desc(dt)))
    for kind in ('cold','hot'):
        merged=[];render=0;compute=0;count=0;gpu_invalid=0
        for r in runs:
            tag=r['tag']
            if r['v']!=v or kind not in tag:continue
            vals=r['vals']
            n=r['n']
            assert not sum(vals[k] for k in ['errors','wrong','oom','tmo','ptmo','active','pending'])
            raw=(p/(tag+'.bin')).read_bytes()
            assert len(raw)==n*8*48 and vals['checked']==vals['handoffs']==16*n
            count+=1
            times=[];previous=0
            for ix,(a,b,c,d,gs,ge) in enumerate(struct.iter_unpack('<6Q',raw)):
                j,k=divmod(ix,n)
                assert (k==0 or previous<=a) and a<=b<=c<=d
                previous=d
                times.extend((b-a,d-c))
                gpu_invalid+=not (a<=gs<=ge)
                if max(b-a,d-c)<50000000:continue
                for eng,start,end in [('render',a,b),('compute',c,d)]:
                    if end-start<50000000:continue
                    render+=int(eng=='render');compute+=int(eng=='compute')
                    parts=['']*3
                    if eng=='compute' and a<=gs<=ge:
                        x=min(max(start,gs),end);y=min(max(start,ge),end)
                        parts=[(x-start)/1e6,(y-x)/1e6,(end-y)/1e6]
                    events.append(dict(v=v,tag=tag,wall=r['wall'],queue=j,iteration=k,engine=eng,ms=(end-start)/1e6,start_ns=start,end_ns=end,render_gpu_start=gs,render_gpu_end=ge,pre_gpu_ms=parts[0],gpu_ms=parts[1],post_gpu_ms=parts[2],temp_pre=r['temp'],temp_post=r['post']))
            info=desc(times)
            assert abs(info['maximum']-vals['max'])<.000051 and info['ge50']==vals['ge50'] and info['gt50']==vals['over50']
            merged.extend(times)
            detail.append(dict(v=v,tag=tag,kind=kind,wall=r['wall'],block=int(tag[1:3]),wall_s=r['elapsed'],load_s=vals['elapsed_ms']/1000,rate=vals['rate'],temp_pre=r['temp'],temp_post=r['post'],**info))
        if merged:
            metrics=desc(merged)
            assert render+compute==metrics['ge50']
            subset=[x for x in detail if x['v']==v and x['kind']==kind]
            stats.append(dict(v=v,kind=kind,jobs=count,render50=render,compute50=compute,per100k=metrics['ge50']*100000/len(merged),runs50=sum(x['ge50']>0 for x in subset),runsmedian99=st.median(x['p99'] for x in subset),load_seconds=round(sum(x['load_s'] for x in subset),3),rate=round(len(merged)/2/sum(x['load_s'] for x in subset),2),invalid_gpu=gpu_invalid,**metrics))
    lines=(p/f'memory-{v}.log').read_text().splitlines()
    pid=verify(v,'memory-'+v)
    assert fields(lines[0])['pid']==pid and fields(lines[0])['opt']==(v=='C')
    draws={};found={}
    for line in lines[1:]:
        x=fields(line)
        if line.startswith('DRAW '):draws[x['seq']]=x;continue
        assert line.startswith('MEM ')
        found[x['seq'],x['phase']]=x
        mem.append(dict(v=v,pid=pid,**x))
    idle=[]
    for i in sorted(draws):
        if (i,'idle') not in found:continue
        l,f,t=(found[i,k] for k in ['live','free','idle'])
        assert l['textures']==96 and l['heaps']==(96 if v=='C' else 0)
        assert t['time']>f['time']>l['time']
        cycles.append(dict(v=v,**draws[i],live_gpu=l['gpu'],free_gpu=f['gpu'],idle_gpu=t['gpu'],free_tex=f['textures'],free_heaps=f['heaps'],idle_tex=t['textures'],idle_heaps=t['heaps'],idle_ms=(t['time']-f['time'])/1e6,rss=t['rss'],footprint=t['footprint'],malloc=t['malloc'],blocks=t['blocks']))
        idle.append(t)
    if idle:
        z=[x for x in cycles if x['v']==v]
        last=found.get((len(idle),'final'),idle[-1])
        health.append(dict(v=v,pid=pid,cycles=len(idle),elapsed_s=(last['time']-found[-1,'base']['time'])/1e9,created=sum(x['new'] for x in z),pixels=sum(x['pixels'] for x in z),wrong=sum(x['wrong'] for x in z),idle_tex=max(x['idle_tex'] for x in z),idle_heaps=max(x['idle_heaps'] for x in z),idle_nonzero=sum(bool(x['idle_tex'] or x['idle_heaps']) for x in z),maxFreeCache=max(x['free_gpu']-x['idle_gpu'] for x in z),minIdleMs=min(x['idle_ms'] for x in z),maxIdleMs=max(x['idle_ms'] for x in z),finalGPU=last['gpu'],finalFootprint=last['footprint'],finalRSS=last['rss']))
        for k in ('gpu','footprint','rss','malloc','blocks'):
            x=[t[k] for t in idle]
            scale=1 if k=='blocks' else 1048576
            median=lambda a:round(st.median(a)/scale,5) if a else ''
            memsum.append(dict(v=v,key=k,first=x[0]/scale,early=median(x[15:45]),middle=median(x[75:105]),late=median(x[-30:]),maximum=max(x)/scale,final=last[k]/scale,count=len(set(x))))
events.sort(key=lambda r:r['start_ns'])
for key,rows in [('events',events),('jobs',detail),('queues',stats),('frame_jobs',frames),('frames',paced),('memory',mem),('cycles',cycles),('health',health),('trends',memsum)]:table(key,rows)
totals=[]
for v in 'ABC':
    x=[r for r in detail if r['v']==v]
    if not x:continue
    en=[r for r in events if r['v']==v]
    end=groups=0
    for r in en:
        if r['start_ns']>end:groups+=1
        end=max(end,r['end_ns'])
    totals.append(dict(v=v,checked=sum(t['n'] for t in x),ge50=len(en),gt50=sum(t['gt50'] for t in x),maximum=max(t['maximum'] for t in x),overlap_groups=groups,runs50=sum(t['ge50']>0 for t in x),jobs=len(x),per100k=len(en)*1e5/sum(t['n'] for t in x)))
io=[x for x in temps if 'io' in x]
therm=dict(n=len(temps),min=min(t['temp'] for t in temps),max=max(t['temp'] for t in temps),ge95=sum(t['temp']>=95 for t in temps),stops=sorted(x.stem for x in p.glob('*incomplete*.log')),io_samples=len(io),max_counts={k:max(t['io'][k] for t in io) for k in io[0]['io']})
result=dict(totals=totals,queues=stats,frames=paced,health=health,trends=memsum,thermal=therm)
(out/'summary.json').write_text(json.dumps(result,indent=2))
for x in totals+paced+health:print(x)
print(therm)
