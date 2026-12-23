from timeline import *
def analyze(n):
 d=json.load(open(n+'.json'));assert d['session']==json.load(open('boot.json'))['session'] and not d['issues'] and not d['observations'] and not d['rare']['faultCount']
 p=d['q7']['push']; g=d['q7']['display']; q=d['q6']['rows']
 print(n,d['time'],p['end'],g['end'],p['excluded'],g['excluded'],d['gt1']['changed'])
 times=sorted(t for _,t,k,c in p['rows'])
 print('push cost',summary([c for _,t,k,c in p['rows'] if c!=None]))
 for tier in [0,2]:
  h=[t for i,t,l,*_ in q if l==tier and times[0]+5000<t<times[-1]-5000]
  print(tier,len(h),*[sum(0<=t+shift-times[bisect_right(times,t+shift)-1]<100 for t in h) for shift in (-4000,0,4000)])
 seq=sorted((t,k) for _,t,k,c in g['rows'] if k in (2,6))
 print('display',len(seq),sum(x[1]==y[1] for x,y in zip(seq,seq[1:])))
 for kind in (2,6):
  v=[b-a for (a,x),(b,y),(c,z),(f,w) in zip(seq,seq[1:],seq[2:],seq[3:]) if x==kind and x!=y and x==z and y==w]
  print(kind,summary(v),sum(x>8333 for x in v))
for n in sys.argv[1:]:analyze(n)
