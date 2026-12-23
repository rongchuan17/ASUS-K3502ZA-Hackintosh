from classify import *
from owners import load
base=next(Path('..').glob('213-*/trial'))
owners,samples=load(tag)
source=collections.defaultdict(dict)
for line in open(base/'d.err'):
 p=line.split()
 if p[0]!='queue':continue
 i,k,t,z=map(int,p[1:])
 if i in (-1,0):source[i][k]=(t,z)
assert len(cs)==len(j['ccs'])==2
for line in list(open(base/'d.txt'))[:2]:
 i,m,enc,start,ret,rend,end,w,cs0,ce,rs,re=map(int,line.split())
 assert len(source[i])==2
 for k,(t,z) in source[i].items():
  assert owners[k].endswith(', dual')
  assert any(round(a*1000)==t and round(b*1000)==z for _,_,a,b,_ in samples[k])
  elapsed=z-source[i-1].get(k,(0,0))[1]
  assert (elapsed==ce-cs0)!=(elapsed==re-rs)
  idx=int(elapsed==ce-cs0)
  gstart,gend=(cs0,ce) if idx else (rs,re)
  hit=[(x,y,h) for x,y,h in jobs(ev[idx]) if start/1000<=x<y<=end/1000 and abs(x-gend/1000 if not idx else x-gstart/1000)<100]
  (x,y,h),=hit
  print(i,k,'engine',idx,'context',h,'submitted->active,active span,metal span us',round(x-t/1000),round(y-x),round(elapsed/1000))
  if idx:
   (u,v,c),=[r for r in j['ccs'] if abs(r[1]-y)<15]
   print('submit-Q3',round(t/1000-u),'Q3 span',v-u,'callback',c)
