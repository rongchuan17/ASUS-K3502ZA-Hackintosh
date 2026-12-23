"""Offline retention checks. With --progress, summarize common rows without updating analysis."""
from pathlib import Path
import re,csv,json,sys,statistics as st,ast
root=Path(__file__).resolve().parents[1]
p=root/'证据/mem30';o=root/'分析'
partial='--progress' in sys.argv
M=2**20
def tokens(s):
    return {k:int(v) if v.lstrip('-').isdigit() else v for k,v in re.findall(r'(\w+)=(\S+)',s)}
def table(name,rows):
    if partial or not rows:return
    with (o/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def getscan(path,pid):
    s=path.read_text()
    assert re.search('/usr/bin/leaks 0',s) and re.search('/usr/bin/vmmap 0',s)
    h=re.search(r'Process %d: (\d+) nodes malloced for (.+)'%pid,s)
    r=re.search(r'Process %d: (\d+) leaks for (\d+) total leaked bytes'%pid,s)
    g=re.search(r'IOAccelerator \(graphics\)\s+(\S+)\s+(\S+)\s+(\S+).*?\s+(\d+)\s*$',s,re.M)
    unmapped=next((line.split(')')[1].split() for line in s.splitlines() if line.startswith('owned unmapped (graphics)')),['-']*8)
    zone=next(line.split()[1:] for line in s.splitlines() if line.startswith('DefaultMallocZone_'))
    return dict(nodes=int(h[1]),heap=h[2],leaks=int(r[1]),lost_bytes=int(r[2]),graphics_vm=g[1],graphics_resident=g[2],graphics_dirty=g[3],regions=int(g[4]),owned_resident=unmapped[1],owned_dirty=unmapped[2],owned_regions=unmapped[7],malloc_resident=zone[1],malloc_live=zone[5],malloc_frag=zone[6],malloc_count=zone[4])
def mib(n):return round(n/M,5)
vs='ABCDE'
lines={v:(p/f'{v}.log').read_text().splitlines() for v in vs}
raw={v:[tokens(l) for l in lines[v] if l.startswith('MEM ') and ' source=' in l] for v in vs}
n=min(sum(t['phase']=='late' and t['seq']>=0 for t in raw[v]) for v in vs)
log=(p.parent/'mem30.log').read_text()
if not partial:
    assert n==300 and re.search(r' PASS [\d.]+\s*$',log)
    assert log.count('A7CCA650-C53C-46AA-BCD0-F28440487E12')==2
mon=[]
for line in log.splitlines():
    m=re.match(r'^(\S+ \S+) (-?\d+) (\d+) (\{.+\})$',line)
    if m:
        mon.append(dict(wall=m[1],seq=int(m[2]),temp=int(m[3]),**ast.literal_eval(m[4])))
if not partial:
    assert [x['seq'] for x in mon]==list(range(-1,301))
    for name in list(mon[0])[3:-2]:assert len({t[name] for t in mon})==1
table('retention_monitor',mon)
rows=[];scans=[];stats=[];sweep=[];controls=[];drawn=[];win=[];drops=[]
for v in vs:
    b=v in 'DE'
    pid=tokens(lines[v][0])['pid']
    assert tokens(lines[v][0])['opt']==(v in 'CE')
    version='v4.30' if v in 'AD' else 'v4.30.1'
    assert re.findall(r'v9mtlinitfix (v[.0-9]+):alloc_only pid=(\d+)\] installed hooks',(p/f'{v}.err').read_text())==[(version,str(pid))]
    allmem=raw[v]
    r={(x['seq'],x['phase']):x for x in allmem}
    assert len(r)==len(allmem) and all(a['time']<z['time'] for a,z in zip(allmem,allmem[1:]))
    base=r[-1,'late']
    items={t['seq']:t for t in map(tokens,(l for l in lines[v] if l.startswith('BUFFER ' if b else 'BATCH ')))}
    count=min(n,48) if b else n
    assert set(range(count))<=items.keys()
    if not partial:assert len(items)==count and len(r)==3+2*n+2*count
    def seq(key):return [r[i,key] for i in range(n)]
    idle=seq('idle');late=seq('late')
    free=[r[i,'free'] for i in range(count)]
    for i in range(count):
        x=items[i];y=r[i,'live']
        w=[256,32,128,256,64,320,32,128,256,32,128,256][i%12];h=180 if w==320 else w
        if b:
            assert x['bytes']==((w*4+255)//256)*256*h*12 and y['shared']==1
        else:
            assert (x['w'],x['h'],x['bgra'],x['new'])==(w,h,(i//12+i)%2,288)
            assert y['source']==1 and y['textures']==96 and y['heaps']==96*(v=='C')
        assert y['time']<free[i]['time']<idle[i]['time']<late[i]['time']
    final=r[n,'final'] if not partial else late[-1]
    a=idle+late+[final]
    weak=['textures','heaps','shared','source']
    elapsed=lambda t:round((t['time']-base['time'])/1e9,4)
    for t in allmem:rows.append(dict(v=v,pid=pid,elapsed_s=elapsed(t),**t))
    z=dict(v=v,pid=pid,cycles=n,elapsed_s=elapsed(final),targets=0 if b else 288*n,multisample=0 if b else n,buffers=count if b else 0,
        baseline_bytes=base['gpu'],peak_live_bytes=max(r[i,'live']['gpu'] for i in range(count)),
        peak_free_extra=max(x['gpu']-base['gpu'] for x in free),peak_free_heaps=max(x['heaps'] for x in free),
        min_free_idle_s=round(min((idle[i]['time']-x['time'])/1e9 for i,x in enumerate(free)),5),
        idle_gpu_diff=sum(t['gpu']!=base['gpu'] for t in idle),late_gpu_diff=sum(t['gpu']!=base['gpu'] for t in late),
        weak_nonzero=sum(any(t[k] for k in weak) for t in a),end_gpu=final['gpu'],end_rss=mib(final['rss']),end_phys=mib(final['footprint']),end_malloc=mib(final['malloc']))
    stats.append(z)
    for key in ['gpu','rss','footprint','malloc','blocks']:
        vals=[t[key] for t in idle]
        scale=1 if key=='blocks' else M
        med=lambda x:round(st.median(x)/scale,5) if x else None
        sweep.append(dict(v=v,key=key,unit='count' if scale==1 else 'MiB',base=med([base[key]]),first=med(vals[:1]),median25_48=med(vals[24:48]),median133_156=med(vals[132:156]),median277_300=med(vals[276:300]),min=med([min(vals)]),max=med([max(vals)]),last=med([final[key]])))
    if b:
        ref=idle[count-1]
        prefix=[sum(items[i]['bytes'] for i in range(j)) for j in range(count+1)]
        for i in range(count,n):
            if idle[i]['rss']==idle[i-1]['rss']:continue
            delta=ref['rss']-idle[i]['rss']
            j=min(range(len(prefix)),key=lambda k:abs(prefix[k]-delta))
            drops.append(dict(v=v,cycle=i+1,elapsed_s=elapsed(idle[i]),since_last_buffer_s=round(elapsed(idle[i])-elapsed(ref),3),
                cumulative_rss_drop_bytes=delta,drop_MiB=mib(delta),nearest_prefix_buffers=j,difference_bytes=delta-prefix[j],
                phys_MiB=mib(idle[i]['footprint']),metal_bytes=idle[i]['gpu']))
        controls.append(dict(v=v,buffer_MiB=mib(sum(items[i]['bytes'] for i in range(count))),rss_growth=mib(ref['rss']-base['rss']),phys_growth=mib(ref['footprint']-base['footprint']),after_s=round(elapsed(final)-elapsed(ref),2),after_rss_delta=mib(final['rss']-ref['rss']),after_phys_delta=mib(final['footprint']-ref['footprint'])))
    else:
        t=[x for x in csv.DictReader((o/'cycles.csv').open(encoding='utf-8-sig')) if x['v']==v]
        size=sum(((int(x['w'])*4+255)//256)*256*int(x['h'])*12 for x in t)
        assert all(int(x['pixels'])==int(x['w'])*int(x['h'])*24 for x in t)
        drawn.append(dict(v=v,rounds=len(t),total_readback_buffer_MiB=mib(size),first_rss=mib(int(t[0]['rss'])),last_rss=mib(int(t[-1]['rss'])),first_phys=mib(int(t[0]['footprint'])),last_phys=mib(int(t[-1]['footprint'])),first_malloc=mib(int(t[0]['malloc'])),last_malloc=mib(int(t[-1]['malloc'])),idle_gpu_MiB=sorted(set(mib(int(x['idle_gpu'])) for x in t))))
    for start in range(0,n-23,24):
        w=idle[start:start+24]
        win.append(dict(v=v,begin=start+1,end=start+24,**{k+'_'+f:mib(fn([a[k] for a in w])) for k in ('rss','footprint','malloc','gpu') for f,fn in [('min',min),('median',st.median),('max',max)]}))
    for checkpoint in [24,150,300]:
        if checkpoint<=n:scans.append(dict(v=v,cycle=checkpoint,**getscan(p/f'scan-{checkpoint}-{v}.txt',pid)))
    print(v,n,'diff/late/held',z['idle_gpu_diff'],z['late_gpu_diff'],z['weak_nonzero'],'end RSS/phys/malloc',z['end_rss'],z['end_phys'],z['end_malloc'],'blocks',final['blocks'])
for row in controls:print(row)
print('monitor',len(mon),min(x['temp'] for x in mon),max(x['temp'] for x in mon),'scans',len(scans),'leaks',sum(x['leaks'] for x in scans))
for name,data in [('buffer_drops',drops),('retention_periods',win),('retention',rows),('retention_summary',stats),('retention_windows',sweep),('retention_scans',scans),('buffers',controls),('resolve-memory',drawn)]:table(name,data)
