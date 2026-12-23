from activity import *
from bisect import bisect_right
def waits(e):
 for a,b,c,d in zip(e,e[1:],e[2:],e[3:]):
  if (a[2],b[2],c[2],d[2])!=(1,0x888,1,24):continue
  if not a[3]==b[4]==b[5]==c[3]==d[4]==d[5]!=2047:continue
  if not all((i[1]+1)%6==j[1] and i[0]<j[0] for i,j in [(a,b),(b,c),(c,d)]):continue
  yield b[0],c[0],d[0],a[3]
def summary(v):
 if not v:return 'empty'
 v=sorted(v)
 return (len(v),*[round(v[int((len(v)-1)*p)],1) for p in [.5,.95,1]])
def report(path):
 ev=events(path);b=list(waits(ev[2]));r=list(jobs(ev[0]));cc=list(jobs(ev[1]))
 print(path,'wait notifications',sum(a[2]==0x888 for a in ev[2]),'linked',collections.Counter(c for x,y,z,c in b))
 print('pause,tail us N/median/p95/max',summary([y-x for x,y,z,c in b]),summary([z-y for x,y,z,c in b]))
 for adj in [0,-8333,8333]:
  hit=[];no=[];byctx=collections.Counter()
  for x,y,z,c in b:
   x+=adj;y+=adj
   if not r or x<r[0][0] or y>r[-1][1]:continue
   rr=[(u,v,k) for u,v,k in r if u<=x<v]
   if len(rr)!=1:no.append(y-x);continue
   u,v,k=rr[0];byctx[k]+=1
   hit.append((y-v,y-x,v-x))
  print('shift',adj,'active at wait',byctx,'resume - RCS end',summary([w[0] for w in hit]),'within 0..100',sum(0<=w[0]<=100 for w in hit),'other',summary(no))
 print('CCS intersect',sum(any(u<y and v>x for u,v,k in cc) for x,y,z,c in b))
if __name__=='__main__':
 for p in sys.argv[1:]:report(p)
