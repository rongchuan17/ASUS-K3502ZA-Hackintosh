from pathlib import Path
import json,struct,re,math
def gap(t):return max((b-a)*1e3 for a,b in zip(t,t[1:]))
for p in sorted(Path('.').glob('?C.ws')):
 n=p.stem
 for tag in ('before','after'):
  f=Path(n+'-'+tag+'.json')
  assert f.stat().st_size
  d=json.loads(f.read_text())
  assert not d['issues'] and not d['observations'] and d['counters']['bcs5-count']==0
 z=Path(n+'-dual.bin').read_bytes()
 assert struct.unpack_from('<5I',z)==(0x31444352,1,72,8,200)
 x=list(struct.iter_unpack('<9Q',z[20:]))
 assert len(x)==1600 and all(0<a<=b<=c<=d<=done and a<=gs<=ge<=cs<=ce<=done and c<=cs for a,b,c,d,gs,ge,cs,ce,done in x)
 l=Path(n+'-dual.log').read_text()
 assert 'errors=0 wrong=0' in l and 'tmo=0 active=0 pending=0' in l
 r=[list(map(float,l.split())) for l in p.with_suffix('.txt').read_text().splitlines()]
 assert all(t[6]==4 for t in r)
 ws=[a.split() for a in p.read_text().splitlines()]
 assert ws[-1][0]=='END'
 first=max((len(set(a[3] for a in ws if a[0]=='Q' and a[2]==i)),i) for i in set(a[2] for a in ws if a[0]=='Q'))[1]
 q=[(int(a[1])/1e9,int(a[3])/1e9,int(a[4])) for a in ws if a[0]=='Q' and a[2]==first]
 submits=sorted(set(t for _,t,_ in q))
 cv=[int(a[1])/1e9 for a in ws if a[0]=='V']
 stamps={int(a):int(b)/1e9 for a,b in re.findall('STAGE (\d+) (\d+)',l)}
 order='KR' if 'KFIRST 1' in l else 'RK'
 assert min(row[0] for row in x)/1e9>=stamps[401]
 cmd=[list(map(int,k.split()[1:])) for k in l.splitlines() if k.startswith('CMD ')]
 assert len(cmd)==16 and len(set(tuple(t[:2]) for t in cmd))==16
 snap=[list(map(int,k.split()[1:])) for k in l.splitlines() if k.startswith('SNAP ')]
 ids=sorted(item[1] for item in snap if item[0]==0)
 assert len(ids)==8 and all(t[2:]==[0,0] for t in snap if t[0]==0)
 for i,tag in enumerate(order+'S'):
  start=stamps[[201,301,401][i]]
  end=stamps[[300,400][i]] if i<2 else max(t[-1] for t in x)/1e9
  assert r[0][0]<start<end<max(t[5] for t in r)
  lo,hi=start-.05,start+.2
  y=[t for t in r if lo<=t[5]<=hi]
  missing=sum(lo<=t[2]<=hi and t[5]<=0 for t in r)
  u,v=max(zip(y,y[1:]),key=lambda pair:pair[1][5]-pair[0][5])
  sub=[t for t in submits if lo<=t<=hi]
  a,b=max(zip(sub,sub[1:]),key=lambda pair:pair[1]-pair[0])
  g=[val for _,t,val in q if t==a]
  reads=[(int(t[1])/1e9,int(t[2])/1e9,int(t[4])/1e9) for t in ws if t[0]=='R' and t[3]==first and lo<=int(t[1])/1e9<=hi]
  hold=sum(m>=a and e<b and stamp==a for m,e,stamp in reads)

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
