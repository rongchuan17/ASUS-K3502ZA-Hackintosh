from pathlib import Path
s=Path('kernel_stats.py').read_text().replace("3?C.ws","?C.ws")
s=s[:s.index(' order=')]+''' order='KR' if 'KFIRST 1' in l else 'RK'
 assert min(row[0] for row in x)/1e9>=stamps[401]
 cmd=[list(map(int,k.split()[1:])) for k in l.splitlines() if k.startswith('CMD ')]
 assert len(cmd)==16 and len(set(tuple(t[:2]) for t in cmd))==16
 snap=[list(map(int,k.split()[1:])) for k in l.splitlines() if k.startswith('SNAP ')]
 ids=sorted(item[1] for item in snap if item[0]==0)
 assert len(ids)==8 and all(t[2:]==[0,0] for t in snap if t[0]==0)
 for i,tag in enumerate(order+'S'):
  start=stamps[[201,301,401][i]]
  end=stamps[[300,400][i]] if i<2 else max(t[-1] for t in x)/1e9
'''+s[s.index('  assert r[0]'):s.index('  print(n,tag,')]
s+="""
  print(n,i,tag,'duration,display,WS,hold,miss',round((end-start)*1000,3),round((v[5]-u[5])*1000,3),round((b-a)*1000,3),hold,missing)
  if i==2:continue
  out=[]
  for j,m,engine,t0,t1,ks,ke,gs,ge,scheduled,done in cmd:
   if m!=i:continue
   assert (engine==1)==(tag=='K') and t0<=t1<=done and t0<=ks<=ke and gs<=ge<=done
   stamp,gpu=next(t[2:] for t in snap if t[0]==m+1 and t[1]==ids[j])
   assert t0<=stamp<=done
   out.append([t1-t0,ks-t1,ke-ks,gs-ke,ge-gs,stamp-ke,scheduled-ke])
  print('max ms commit post kernel GPUwait GPUrun stampDelta scheduledDelta',*[round(max(z)/1e6,4) for z in zip(*out)])
"""
Path('stats.py').write_text(s)
