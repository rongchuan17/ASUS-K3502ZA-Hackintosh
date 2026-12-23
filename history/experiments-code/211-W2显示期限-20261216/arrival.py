from reverse import *
push=sorted(r[1] for r in d['q7']['push']['rows'])
display_events=sorted((r[1],r[2]) for r in d['q7']['display']['rows'])
chosen={v[0]:v for ss in ds for v in ss['choices']['rows']}
def profile():
 r=[];ambiguity=collections.Counter()
 for seq,x,a,b,t,u,pre,span,cost,ctx,s,y in high:
  if y-s<2000 or seq-1 not in q:continue
  select=q[seq][1];prior=q[seq-1][1]
  pushes=push[bisect.bisect_right(push,prior):bisect.bisect_right(push,select)]
  ambiguity[len(pushes),chosen[seq][4]]+=1
  if len(pushes)!=1 or chosen[seq][4]!=1:continue
  p=pushes[0]
  r.append((p-s,select-p,x-s,y-x,a-y,b-y))
 print('push counts,depth',ambiguity)
 describe('push-CCSbegin,select-push,submit-CCSbegin,residual,entryOffset,exitOffset',r)
 print('push earlier',sum(z[0]<0 for z in r),'push >100us later',sum(z[0]>100 for z in r))
 print('selected earlier than CCS active',sum(q[v[0]][1]<v[-2] for v in high if v[-1]-v[-2]>=2000))
def paired():
 exp=[];free=[]
 for seq,x,a,b,t,u,pre,span,cost,ctx,s,y in high:
  if y-s>=2000:exp.append([x,u,pre,span,y-x,b-y])
  elif not any(x<cy and cx<b for cx,cy,_ in cs):free.append([x,u,pre,span,0,0])
 for lim in (50000,100000,250000):
  pairs=[]
  used=set()
  for gap,i,jj in sorted((abs(f[0]-v[0]),i,jj) for i,v in enumerate(exp) for jj,f in enumerate(free) if abs(f[0]-v[0])<lim):
   if ('a',i) in used or ('b',jj) in used:continue
   used.update([('a',i),('b',jj)])
   x,u,p,h,res,tail=exp[i];_,w,k,m,_,_=free[jj]
   pairs.append((u-w,p-k,h-m,res,u-w-res,abs(u-w-res),abs(u-w)))
  describe(str(lim)+' delta-age,pre,span,residual,error,abs-error,abs-delta',pairs)
  print('slower,improved prediction',sum(v[0]>0 for v in pairs),sum(v[-2]<v[-1] for v in pairs))
if __name__=='__main__':profile();paired()
