from pathlib import Path
import json,hashlib,re,datetime as dt,statistics as st,struct
cap=next(Path('..').glob('230-*/captures/20261217-223427-*'))
f=cap/'223825.gpuRestart'
assert hashlib.sha256(f.read_bytes()).hexdigest()=='546015fac41a0e77f3e63cf0290d02eeeea78acfe020556cf9353ea8208ef5b5'
g=f.read_text()
stamps={int(i):(int(a,16),int(b,16)) for i,a,b in re.findall(r'^\s*(\d+):\s+(0x\w+)\s+(0x\w+) <- BUSY',g,re.M)}
print('Report',stamps)
assert stamps[27]==(1953,1952) and stamps[32]==(82847,82846)
u=sorted(cap.glob('*ui-timeout-v1.bin'))[-1].read_bytes()
assert struct.unpack_from('<I',u,36)==(27,) and struct.unpack_from('<4I',u,312)==(7,209,27,27)
assert struct.unpack_from('<2I',u,104)==struct.unpack_from('<2I',u,184)==stamps[27]
b=sorted(cap.glob('*gpu-reset-v1.bin'))[-1].read_bytes()
assert struct.unpack_from('<10I',b,32)==(1,1,0,45,45,256,0x40004000,0,1,0)
views=[struct.unpack_from('<4I6Q',b,88+n*64) for n in range(5)]
assert all(s[0] and s[5] and not any(s[6:9]) for s in views)
assert views[0][4:]==views[2][4:] and views[1]==views[3] and views[1][4:]==views[4][4:]
print('slot pointer equality checked, no pointers exported')
for name,s in zip(['CCS/pre','RCS/pre','CCS/post','RCS/pre-replay','RCS/post-replay'],views):print(name,'bank CSB flag progress',*s[1:4],s[-1])
lines=Path('evidence/gpu.log').read_text().splitlines()
rows=[]
for l in lines:
 m=re.search(r'initial wait for 1 second expired.*stamp (\d+) \(gpu_stamp=(\d+)\)',l)
 if m:rows.append((l[:23],int(m[1]),int(m[2])))
assert len(rows)==43 and rows[0][1:]==stamps[32]
assert sum('GPURestartBegin' in l for l in lines)==sum('GPURestartEnd' in l for l in lines)==1
assert not any('GPURestartSkipped' in l for l in lines)
assert len({a for _,a,_ in rows})==43 and all(a-b==1 for _,a,b in rows)
print('First wait = BCS32 snapshot, later 42 target stamps all distinct, channels not explicit')
print('last wait',rows[-1])
Path('evidence/waits.csv').write_text('time,request,returned\n'+''.join(f'{t},{a},{b}\n' for t,a,b in rows))
sets=sorted(cap.parent.glob('20261217-22*/counters.jsonl'))
sets=[x for x in sets if x.parent.name in ['20261217-223427-967850','20261217-223904-049911','20261217-224046-982982','20261217-224226-459309']]
assert len(sets)==4
data=sorted((json.loads(l) for p in sets for l in p.read_text().splitlines()),key=lambda x:x['at'])
print('query errors',[x['at'] for x in data if 'error' in x['xe']])
data=[x for x in data if 'error' not in x['xe']]
for i,j in [('22:35:03','22:38:17'),('22:38:28','22:38:56'),('22:42:34','22:43:51')]:
 v=[x for x in data if i<=x['at'][11:]<j]
 a,b=v[0],v[-1]
 seconds=(dt.datetime.fromisoformat(b['at'])-dt.datetime.fromisoformat(a['at'])).total_seconds()
 print(a['at'][11:],b['at'][11:],len(v),'RCS CCS BCS submissions/s',*[round((b['xe']['perf-rb-submits-'+k]-a['xe']['perf-rb-submits-'+k])/seconds,2) for k in ('rcs','ccs','bcs')], 'median busy estimate',st.median(x['xe']['gt-busy-pct'] for x in v))
