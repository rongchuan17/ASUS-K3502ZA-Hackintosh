from join import *
rows=[]
for f,i,late,x,s,c,e,p,u,d in windows():
 if s-x>=8333:continue
 matches=[(t,age,cost) for t,age,cost,eng,done,changed in d['phase']['events'] if eng=='rcs' and done and not changed and age<16383 and -800<=t-age-s<=300]
 pick=[t for _,t,tier,b,r,*_ in p if r=='attempt' and b==1 and tier==0 and -800<=t-s<=300]
 if len(matches)!=1:rows.append((late,s-x,None,None,None,None));continue
 t,age,cost=matches[0]
 rows.append((late,s-x,c-t,t-x,age,any(abs(m-(t-age))<100 for m in pick)))
def stats(v):
 v=sorted(v)
 return [v[int((len(v)-1)*p)] for p in [.1,.5,.9]] if v else []
for late in [0,1]:
 for a,b in [(0,8333),(0,3500),(3500,4500),(4500,5500),(5500,8333)]:
  g=[r for r in rows if r[0]==late and a<=r[1]<b]
  h=[r for r in g if r[2]!=None]
  print(late,a,b,len(g),len(h),sum(r[5] for r in h),'delta',stats([r[2] for r in h]),'age',stats([r[4] for r in h]),'completed<8333',sum(r[3]<8333 for r in h),'1ms',sum(950<=r[2]<=1250 for r in h))
