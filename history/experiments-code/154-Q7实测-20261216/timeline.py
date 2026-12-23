from series import *
def summary(x):
 if not x:return '-'
 x=sorted(x)
 return [len(x),round(st.median(x)),round(x[int(len(x)*.95)]),round(x[-1])]
def extract(n):
 d=json.load(open(n+'-after.json'))
 v=[list(map(float,l.split())) for l in open(n+'.panel')]
 assert len(v)==int(open(n+'.display').readlines()[1].split('frames=')[1]) and all(x[6]==4 for x in v)
 assert d['session']==json.load(open('boot.json'))['session'] and not d['issues'] and not d['observations'] and not d['rare']['faultCount']
 push,disp=[d['q7'][k]['rows'] for k in ('push','display')]
 for seq in (push,disp):
  assert all(x[0]+1==y[0] for x,y in zip(seq,seq[1:]))
 ticks={k:sorted(t for i,t,z,c in disp if z==k) for k in range(2,7)}
 ticks[1]=sorted(t for i,t,z,c in push)
 print(n,'sampled costs',*[summary([c for i,t,z,c in disp+push if z==k and c is not None]) for k in range(1,7)])
 out=[]
 for a,b in zip(v,v[1:]):
  t=round(a[5]*1e6)
  if not 0<a[5]<b[5] or not max(ticks[1][0],ticks[2][0],ticks[6][0])+40000<t<min(ticks[1][-1],ticks[2][-1],ticks[6][-1])-40000:continue
  row={'long':b[5]-a[5]>.0125,'t':t,'dt':round((b[5]-a[5])*1e6)}
  for k,seq in ticks.items():
   j=bisect_left(seq,t)
   row[k]=[s-t for s in seq[bisect_left(seq,t-60000):bisect_right(seq,t+60000)]]
  out.append(row)
 return out
if __name__=='__main__':
 allrows=[]
 for n in sys.argv[1:]:
  r=extract(n);allrows+=r
  print(n,len(r),sum(x['long'] for x in r))
 for lng in (False,True):
  v=[r for r in allrows if r['long']==lng]
  for k in range(1,7):
   z=[r[k] for r in v]
   print(lng,k,'prev',summary([-max(i for i in a if i<0) for a in z if min(a or [0])<0]),'next',summary([min(i for i in a if i>=0) for a in z if max(a or [-1])>=0]),'empty',*[sum(not any(j*8333<=i<(j+1)*8333 for i in a) for a in z) for j in range(-2,3)])
