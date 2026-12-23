from series import *
def events(n):
 d=json.load(open(n+'-after.json'))
 assert not d['issues'] and d['observations']==json.load(open('after.json'))['observations'] and not d['rare']['faultCount']
 disp=d['q7']['display']['rows']
 assert not d['q7']['display']['excluded'] and all(y[0]==x[0]+1 for x,y in zip(disp,disp[1:]))
 seq=sorted((t,k) for _,t,k,c in disp if k in [2,6])
 score=0;low=0;high=0;com=[];dep={};sub=[];pending=[]
 for t,k in seq:
  score+=1 if k==2 else -1
  low=min(low,score);high=max(high,score)
  if k==6:com.append(t);dep[t]=score
  else:sub.append(t)
 frames=[list(map(float,l.split())) for l in open(n+'.panel')]
 assert all(r[6]==4 for r in frames) and len(frames)==int(open(n+'.display').readlines()[1].split('frames=')[1])
 load=[]
 if Path(n+'.txt').exists():
  rows=[list(map(int,l.split())) for l in open(n+'.txt')]
  assert len(rows)==168
  for i in range(1,13):
   x=next(x for x in rows if x[0]==i)
   load.append((x[4]/1e3,x[12]/1e3,1<<x[1]))
 check=sorted(t for _,t,k,c in disp if k==5)
 def near(t):
  cand=com[bisect_left(com,t-100):bisect_right(com,t+100)]
  return cand[0] if len(cand)==1 else None
 for a,b in zip(frames,frames[1:]):
  l,r=round(a[5]*1e6),round(b[5]*1e6)
  if not 0<l<r or not com[0]+40000<l<com[-1]-40000:continue
  x,y=near(l),near(r)
  if not x or not y:continue
  i=bisect_left(com,x)
  if com[i+1]!=y:continue
  j=bisect_left(sub,x)
  k=bisect_right(check,x)
  if not j or j>=len(sub) or k>=len(check):continue
  batch=next((m for s,e,m in load if s<=l+8333<s+33333),0)
  pending.append((r-l>12500,dep[x]-low,sub[j]-x,check[k]-x,dep[y]-low,batch,x-sub[j-1],l))
 print(n,'range',high-low,'matched',len(pending),'long',sum(x[0] for x in pending),'by depth',collections.Counter(x[1] for x in pending if x[0]))
 return pending
def report(v):
 for key in sorted(set((x[0],x[1]) for x in v)):
  z=[x for x in v if x[:2]==key]
  print(key,len(z),'nextSubmit check prior',*[round(st.median(r[i] for r in z)) for i in (2,3,6)],'nextDepth',dict(collections.Counter(x[4] for x in z)),'late',sum(x[2]>=8333 for x in z),sum(x[3]>=8333 for x in z))
if __name__=='__main__':
 for group in [sorted(glob.glob('../154-*/[abd].panel')),sys.argv[1:]]:
  rows=[]
  for p in group:rows+=events(p[:-6])
  report(rows)
  for k in (1,2,4,8):
   z=[r for r in rows if r[5]==k]
   if z:print('pack',k,len(z),sum(r[0] for r in z),sum(r[1]>0 for r in z))
