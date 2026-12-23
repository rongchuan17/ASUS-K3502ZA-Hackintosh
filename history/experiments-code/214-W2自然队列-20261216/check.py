from pathlib import Path
import json,struct,sys
for n in sys.argv[1:]:
 a,b=[json.load(open(n+'-'+k+'.json')) for k in ('before','after')]
 assert a['session']==b['session'] and a['expectedUUID']==b['expectedUUID']=='7C981AB8-AD78-310A-B3B1-8DACFDE6D170'
 for v in [a,b]:
  assert not v['issues'] and not v['w2'] and not v['rare']['faultCount'] and v['counters']['bcs5-count']==v['counters']['bcs5-confirmed']==1
  assert not v['counters']['gpu-reset-diag-count']
 for k,v in a['counters'].items():
  if k.startswith(('csb-','bcs5-')) or 'wait-timeout' in k:assert v==b['counters'][k],k
 print(n,a['time'],b['time'],{k:v-a['counters'][k] for k,v in b['counters'].items() if k.startswith('perf-rb-submits-')})
 raw=Path(n+'/events.bin').read_bytes();seq=[]
 for o in range(0,len(raw),163872):
  m,v,c,i,w,f=struct.unpack_from('<6I',raw,o)
  assert (m,v,c,w,f)==(0x31535742,1,4096,40,0);seq.append(i)
 print('chunks',len(seq),'max step',max(y-x for x,y in zip(seq,seq[1:])))
 assert all(0<=y-x<4096 for x,y in zip(seq,seq[1:]))
