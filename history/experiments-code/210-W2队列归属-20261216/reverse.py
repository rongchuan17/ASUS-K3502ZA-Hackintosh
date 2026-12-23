from classify import *
def describe(title,r):
 print(title,len(r))
 if not r:return
 for col in zip(*r):
  v=sorted(col);print(*(round(v[int((len(v)-1)*k)]) for k in (.1,.5,.9)),end=' / ')
 print()
high=[v for k,v in rows if k==(7,0,1)]
def forward():
 for z in (0,269):
  overlap=[v for v in high if v[-1]-v[-2]>=2000 and (not z or v[9]==z)]
  for case,p in [('before',lambda x:x<-100),('near',lambda x:abs(x)<=100),('after',lambda x:x>100)]:
   r=[(y-x,a-x,b-a,b-y,cb) for _,x,a,b,_,_,_,_,cb,_,s,y in overlap if p(a-y)]
   describe(str(z)+' '+case,r)
  print('near start pairs',sum(abs(a-x)<100 for _,x,a,b,*_ in overlap))
def reverse():
 g=collections.defaultdict(list);ctend=[y for x,y,z in cs]
 for s,t,cb in j['ccs']:
  ends=cs[bisect.bisect_left(ctend,t-15):bisect.bisect_right(ctend,t+1)]
  if len(ends)!=1:continue
  a,b,c=ends[0]
  if a<s-1:continue
  rc=[v for v in high if v[2]<=s<v[3]]
  if len(rc)==1:
   v=rc[0];y=v[3]
   g[c].append((y-s,a-s,b-a,b-y,cb))
  elif not any(s<v[3] and v[2]<t for v in high):g[-c].append((t-s,a-s,b-a,0,cb))
 for k in sorted(g,key=lambda k:-len(g[k]))[:12]:
  describe('ccs '+str(k),g[k])
  if k>0:print('early,close,late',sum(v[3]<-100 for v in g[k]),sum(abs(v[3])<=100 for v in g[k]),sum(v[3]>100 for v in g[k]))
if __name__=='__main__':forward();reverse()
