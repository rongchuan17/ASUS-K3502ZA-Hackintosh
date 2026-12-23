import sys,json,struct,collections
from pathlib import Path
from statistics import median
from activity import jobs,events
from coupled import extract
def analyze(n):
 rows=[list(map(int,x.split())) for x in open(n+'.txt')]
 times={}
 for l in open(n+'.err'):
  if not l.startswith('cb '):continue
  i,j,a,b=map(int,l.split()[1:]);assert (i,j) not in times and a<=b
  times[i,j]=a,b
 groups=collections.defaultdict(list)
 for index,row in enumerate(rows):
  i,m,enc,launch,ret,rend,end,w,cs,ce,rs,re=row
  assert i==index-1 and m==([0,1,2,2,1,0,1,2,0,0,2,1,2,0,1,1,0,2][i] if i>=0 else 0)
  assert enc<=launch<=ret<=rend<=end and end-launch<=50000000
  children=4 if m else 1
  assert all(launch<=times[i,j][0]<=times[i,j][1]<=end for j in range(children))
  assert cs==times[i,0][0] and ce==times[i,children-1][1] and times[i,4]==(rs,re) and launch<=rs<=re<=rend
  tag=n+str(i)
  if not Path(tag+'.json').exists():print('partial',tag);continue
  d=json.load(open(tag+'.json'))
  assert not d['issues'] and not d['w2'] and not d['rare']['faultCount']
  ev=events(tag+'.bin')
  base=launch/1000
  cc=[(x,y,c) for x,y,c in jobs(ev[1]) if base<=x<y<=end/1000]
  q={v[0]:v for v in d['q6']['rows']}
  ages={t:t-x for x,t,h in extract(d)['rcs']}
  matches=[]
  for x,y,c in jobs(ev[0]):
   if not (base<=y<=end/1000+9000 and x<=end/1000):continue
   hits=[(k,t,u if u is not None else ages.get(t)) for k,t,u,h,ch in d['q8'] if -1<=t-y<=15 and not ch]
   if len(hits)!=1:continue
   k,t,u=hits[0]
   if not u or k not in q or abs(q[k][1]-(t-u))>20 or t-u>x+1:continue
   tier=q[k][2]
   if tier==0:
    span=[(a,b) for a,b,_ in cc if a<=t-u<b]
    print('high',i,m,c,'age,pre,active',u,round(x-t+u),round(y-x),'residual,entryOffset,exitOffset',[(round(b-t+u),round(x-b),round(y-b)) for a,b in span])
   if tier==2 and abs(x-re/1000)<=60 and y<=rend/1000:matches.append((x,y,c))
  print('batch',i,m,'host,all,waits',round((rend-enc)/1000),round((end-enc)/1000),w,'ccs',[(round(x-base),round(y-base),c) for x,y,c in cc],'rcs',[(round(x-base),round(y-base),c) for x,y,c in matches])
  if i>=0 and cc and len(matches)==1:
   x,y,c=matches[0]
   groups[m].append([cc[-1][1]-y,cc[-1][1]-cc[0][0],x-base,y-x,c])
 for m,r in sorted(groups.items()):
  print('mode',m,'matched',len(r),'median lead,ccs span,rcs entry,rcs span,ctx',*[round(median(v)) for v in zip(*r)],'lead>100us',sum(v[0]>100 for v in r))
if __name__=='__main__':analyze(sys.argv[1])
