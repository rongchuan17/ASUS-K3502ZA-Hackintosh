from arrival import *
def timeline():
 events=display_events
 intervals=[];last=None;sub=[]
 for t,k in events:
  if k==2:sub.append(t)
  if k!=6:continue
  if last and ct[0]<=last<t<=cs[-1][1] and sub:
   v=[r for r in high if -800<=r[1]-sub[0]<=300]
   if len(v)==1 and last<v[0][1]<t and len(sub)==1:
    seq,x,a,b,cb,age,pre,span,cost,z,s,y=v[0]
    if seq-1 in q:
     p=push[bisect.bisect_right(push,q[seq-1][1]):bisect.bisect_right(push,q[seq][1])]
     if len(p)==1 and chosen[seq][4]==1:
      intervals.append([last,t-last,p[0]-last,x-p[0],x-last,age,cb-last,max(0,y-x),y-s,int(any(x<cy and cx<b for cx,cy,_ in cs)),cb-last-max(0,y-x)])
  last=t;sub=[]
 return intervals
if __name__=='__main__':
 allrows=timeline()
 for name,cond in [('CCS',lambda v:v[7]>=2000),('none',lambda v:not v[8]),('other',lambda v:v[8] and v[7]<2000)]:
  r=[v for v in allrows if cond(v)]
  describe(name+' gap,push,submit-push,phase,age,end,remaining,ccs span,intersect,end-rem',r)
  for limit in [8333,16667]:
   print(limit,'late,late-end,late-after-ideal-removal,after-ideal-push-removal',sum(v[0]>limit*1.5 for v in r),sum(v[5]>limit for v in r),sum(v[9]>limit for v in r),sum(v[5]-v[2]>limit for v in r))
 print('intervals',collections.Counter(round(v[0]/8333) for v in allrows))
