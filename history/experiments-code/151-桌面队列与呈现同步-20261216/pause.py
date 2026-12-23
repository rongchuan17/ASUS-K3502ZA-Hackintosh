from series import *
def pauses(p):
 d=json.load(open(p.with_name(p.stem+'-after.json')))
 assert not d['issues'] and d['session']==json.load(open('boot.json'))['session']
 r=d['q6']['rows'];tt=[x[1] for x in r]
 if not r or tt!=sorted(tt):return []
 h=[x[1] for x in r if x[2:4]==[0,1]]
 spans=d['trace']['intervals_us']
 v=[list(map(float,l.split())) for l in p.read_text().splitlines()]
 out=[]
 for a,b in zip(v,v[1:]):
  t=round(a[5]*1e6)
  if not 0<a[5]<b[5] or not max(h[0],spans[0][1])+40000<t<h[-1]-40000:continue
  k=bisect_left(h,t);left,right=h[k-1:k+1]
  i,j=bisect_left(tt,left),bisect_right(tt,right)-1
  if r[j][0]-r[i][0]!=j-i:continue
  before=r[bisect_left(tt,t-8333):bisect_left(tt,t)]
  between=r[i+1:j]
  empty=[x[1] for x in between if x[4]=='empty']
  wait=max([min(right,y)-max(left,x) for x,y,e,sat in spans if e=='rcs' and not sat]+[0])
  out.append((b[5]-a[5]>.0125,t-left,right-t,right-left,len(empty),sum(x[4]=='no_credit_unprobed' for x in between),wait,max(empty or [left])-left,right-max(empty or [left]),sum(x[2]==0 for x in before)))
 return out
def report(rows):
 for lng in [False,True]:
  for key in ['all','gap','none']:
   v=[x for x in rows if x[0]==lng and (key=='all' or (key=='gap' and x[3]>8333) or (key=='none' and not x[9]))]
   if v:print(lng,key,len(v),'empty credit wait3 lateEmpty',*[sum(x[i]>k for x in v) for i,k in [(4,0),(5,0),(6,3000),(7,6000)]],'median',*[round(st.median(c)) for c in list(zip(*v))[1:]])
for paths in [glob.glob('../14[4-7]-*/*.panel')+glob.glob('../150-*/*.panel'),sys.argv[1:]]:
 rows=[]
 for path in sorted(paths):
  if Path(path).stat().st_size:
   s=pauses(Path(path));rows+=s
   print(path,len(s),sum(x[0] for x in s),sum(x[3]>8333 for x in s),sum(x[0] and x[3]>8333 for x in s))
 report(rows)
