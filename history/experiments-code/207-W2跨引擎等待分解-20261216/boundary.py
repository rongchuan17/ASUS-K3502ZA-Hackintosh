from arrival import *
def examine():
 count=collections.Counter()
 groups=collections.defaultdict(list)
 for seq,x,a,b,t,u,pre,span,cost,ctx,s,y in high:
  if y-s<2000:continue
  idx=bisect.bisect_left(ct,s)
  if idx+1>=len(cs) or idx==0:continue
  prev=cs[idx-1];nxt=cs[idx+1]
  count[ctx,prev[2],nxt[2]]+=1
  groups[ctx].append((s-prev[1],y-s,x-s,y-x,nxt[0]-y,nxt[0]-b))
 print('CCS current,prev,next',count.most_common(10))
 for k,v in sorted(groups.items(),key=lambda u:-len(u[1]))[:4]:
  describe(str(k)+' gapBefore,span,offset,residual,gapAfter,nextStart-RCSexit',v)
  print('next starts within RCS',sum(z[5]<-100 for z in v))
 if not groups:return
 heavy=max(groups,key=lambda k:len(groups[k]));dur=[(x,y) for x,y,c in cs if c==heavy]
 print('heavy',heavy,len(dur),'duration bins ms',collections.Counter(round((y-x)/1000) for x,y in dur).most_common(10))
 for factor in [2,4,8]:
  r=[]
  for seq,x,a,b,t,u,pre,span,cost,ctx,s,y in high:
   if y-s<2000 or ctx!=heavy:continue
   boundary=next(s+(y-s)*k/factor for k in range(1,factor+1) if s+(y-s)*k/factor>x)
   r.append((y-boundary,u-(y-boundary)))
  describe('ideal partitions '+str(factor)+' time saved,age',r)
if __name__=='__main__':examine()
