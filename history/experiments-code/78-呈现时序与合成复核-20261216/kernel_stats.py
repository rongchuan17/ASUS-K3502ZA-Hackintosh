from pathlib import Path
import json,struct,re,math
def gap(t):return max((b-a)*1e3 for a,b in zip(t,t[1:]))
for p in sorted(Path('.').glob('3?C.ws')):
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
 order='RKrc'
 assert min(row[0] for row in x)/1e9>=stamps[301]
 for i,tag in enumerate(order+'S'):
  start=stamps[[191,201,301,401,501][i]]
  end=stamps[[200,300,400,500][i]] if i<4 else max(t[-1] for t in x)/1e9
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
  print(n,tag,'wave,first,cv,present,readyBeforePrev,ws,wsGPU,subStart,showStart',*[round(t*1e3,3) for t in [end-start,max(x[200*j][-1] for j in range(8))/1e9-stamps[401],gap([t for t in cv if lo<=t<=hi])/1e3,v[5]-u[5],u[5]-v[4],b-a,(max(g)-min(g))/1e9,a-start,u[5]-start]],'missing',missing)
  if reads:print('read ms max,interval,unchanged',round(max(end-beg for beg,end,_ in reads)*1e3,3),round(gap([t[0] for t in reads]),3),hold)

 z=[list(map(int,k.split()[1:])) for k in l.splitlines() if k.startswith('KT ')]
 assert len(z)==24
 for j,k,ar,br,ac,bc in sorted(z):
  a,b,c,d,gs,ge,cs,ce,done=x[200*j+k]
  print(n,j,k,'render: commit to kernel, kernel duration, end to GPU, GPU; compute: same',*[round(t/1e6,3) for t in [ar-a,br-ar,gs-br,ge-gs,ac-c,bc-ac,cs-bc,ce-cs]])
