from pathlib import Path
import statistics as st
d=[];g=[]
for p in sorted(Path('.').glob('?C-dual.log')):
 l=p.read_text().splitlines()
 snaps=[list(map(int,t.split()[1:])) for t in l if t.startswith('SNAP ')]
 ids=sorted(x[1] for x in snaps if x[0]==0)
 snap={(a,b):(c,v) for a,b,c,v in snaps}
 assert len(ids)==8 and len(snap)==24
 for t in l:
  if not t.startswith('CMD '):continue
  j,m,engine,t0,t1,ks,ke,gs,ge,scheduled,done=map(int,t.split()[1:])
  ts,gpu=snap[m+1,ids[j]]
  d.append((ts-ke)/1000)
  g.append((gpu-snap[m,ids[j]][1]-(ge-gs))/1000)
assert len(d)==32
for x in [d,g]:print('us min median max',min(x),st.median(x),max(x))
