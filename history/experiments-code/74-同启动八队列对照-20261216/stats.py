from pathlib import Path
import struct,math,json,re
def pct(x,f):return round(sorted(x)[math.ceil(len(x)*f)-1]/1e6,4)
for v in 'AB':
 allw=[];total=hits=0;elapsed=0
 for p in sorted(Path('.').glob('?'+v+'-dual.bin')):
  name=p.name[:2];hdr=p.read_bytes()
  assert struct.unpack_from('<5I',hdr)==(0x31444352,1,72,8,800)
  rows=list(struct.iter_unpack('<9Q',hdr[20:]))
  assert len(rows)==6400 and all(0<a<=b<=c<=d<=done and a<=gs<=ge<=cs<=ce<=done and c<=cs for a,b,c,d,gs,ge,cs,ce,done in rows)
  before,after=[json.loads(Path(name+'-'+tag+'.json').read_text()) for tag in ('before','after')]
  assert not before['issues'] and not after['issues']
  delta={k:after['counters'][k]-val for k,val in before['counters'].items() if k in ('perf-rb-submits-ccs','perf-rb-submits-rcs','perf-rb-submits-bcs','bcs5-count','rcs-q-no-progress')}
  low=max(rows[j*800][0] for j in range(8));high=min(rows[(j+1)*800-1][3] for j in range(8))
  z=Path(name+'-frames.bin').read_bytes()
  fr=list(struct.iter_unpack('<6Q',z[241*8:]))
  assert len(fr)==120
  matched=[(x,dt) for x,dt in zip(fr,struct.unpack_from('<120Q',z,960)) if low<=x[0] and x[3]<=high]
  w=[x[3]-x[0] for x,dt in matched]
  ok=sum(x[3]-x[0]<=8333333 and dt<=10533333 for x,dt in matched)
  txt=p.with_suffix('.log').read_text()
  ms=float(re.search('elapsed_ms=([0-9.]+)',txt)[1])
  assert 'errors=0 wrong=0' in txt and ' tmo=0 ' in txt
  print(name,ok,len(w),'p50 p95 p99 max ms',*[pct(w,q) for q in [.5,.95,.99,1]],'pairs/s',round(6400000/ms,2),delta)
  allw+=w;hits+=ok;total+=6400;elapsed+=ms
 if allw:print(v,hits,len(allw),'p50 p95 p99 max ms',*[pct(allw,q) for q in [.5,.95,.99,1]],'over16.67',sum(x>16666667 for x in allw),'pairs/s',round(total*1000/elapsed,2))
