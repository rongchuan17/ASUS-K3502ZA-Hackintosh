import struct,math,json,statistics as st
from pathlib import Path
def summary(label,x):
 x=sorted(x)
 print(label,'n',len(x),'ms p50 p95 p99 worst',*[round(x[math.ceil(p*len(x))-1]/1e6,4) for p in (.5,.95,.99,1)],'over16.67',sum(y>16666667 for y in x),'over50',sum(y>50000000 for y in x))
v=[int(r.split()[1]) for r in Path('watch.txt').read_text().splitlines() if r.startswith('V ')]
temps=[int(r.split()[3]) for r in Path('watch.txt').read_text().splitlines() if r.startswith('SEC ')]
print('temps',temps)
summary('all display callbacks',[b-a for a,b in zip(v,v[1:])])
def overlap(rows):
 spans=sorted([(x[4],x[5],0) for x in rows]+[(x[6],x[7],1) for x in rows])
 ends=[0,0];both=0;over=[]
 for a,b,i in spans:
  delta=min(ends[1-i],b)-a
  if delta>0:over.append(delta)
  both+=max(0,min(ends[1-i],b)-max(a,ends[i]))
  ends[i]=max(ends[i],b)
 print('cross-type overlapping starts',len(over),'union overlap us',both/1e3,'max single us',max(over,default=0)/1e3)
def counters(name):
 before,after=[json.loads(Path(name+'-'+tag+'.json').read_text()) for tag in ('before','after')]
 assert not before['issues'] and not after['issues']
 print(name,{k:after['counters'][k]-u for k,u in before['counters'].items() if k in ('perf-rb-submits-rcs','perf-rb-submits-ccs','perf-rb-submits-bcs','rcs-q-no-progress','rcs-q-past-tail','bcs5-count')})
allw=[];allhits=0
for n in range(1,5):
 name='load'+str(n);counters(name)
 b=Path(name+'-eight.bin').read_bytes();magic,ver,size,q,count=struct.unpack_from('<5I',b)
 assert (magic,ver,size,q)==(0x31444352,1,72,8)
 rows=list(struct.iter_unpack('<9Q',b[20:]))
 assert len(rows)==q*count and all(0<a<=b<=c<=d<=done and a<=gs<=ge<=cs<=ce<=done and c<=cs for a,b,c,d,gs,ge,cs,ce,done in rows)
 start=max(rows[j*count][0] for j in range(q));end=min(rows[(j+1)*count-1][3] for j in range(q))
 z=Path(name+'-frames.bin').read_bytes()
 intervals=struct.unpack_from('<210Q',z,210*8)
 frames=list(struct.iter_unpack('<6Q',z[421*8:]))
 assert len(frames)==210
 pairs=[(x,dt) for x,dt in zip(frames,intervals) if start<=x[0] and x[3]<=end]
 print(name,'common window ms',(end-start)/1e6,'matched frames',len(pairs))
 if not pairs:continue
 hits=sum(x[3]-x[0]<=8333333 and dt<=10533333 for x,dt in pairs)
 work=[x[3]-x[0] for x,dt in pairs]
 print('hits',hits,'/',len(pairs))
 summary('render probe',work);summary('wait to GPU start',[x[4]-x[2] for x,dt in pairs])
 if n>=3:
  allhits+=hits;allw+=work
  summary('display callbacks',[b-a for a,b in zip(v,v[1:]) if start<=a and b<=end])
  overlap(rows)
print('long rounds hits',allhits,len(allw));summary('combined',allw)
