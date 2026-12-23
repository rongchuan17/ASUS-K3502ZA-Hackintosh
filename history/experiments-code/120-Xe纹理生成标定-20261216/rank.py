import sys,collections,json,statistics as st
for name in sys.argv[1:]:
 q=collections.defaultdict(list);labels={}
 for l in open(name+'.ws'):
  if l.startswith('ACTIVE '):
   _,k,g,label=l.split(maxsplit=3)
   labels[k]=label.strip().split(', ')[-1]
  if l.startswith('R '):
   _,a,b,k,t,g=l.split();q[k].append((int(a)/1e3,int(b)/1e3,int(t)/1e3,int(g)/1e3))
 d=json.load(open(name+'.json'))
 for k,v in q.items():
  ts=sorted(set(t for a,b,t,g in v));result=[]
  for eng in ('rcs','ccs','bcs'):
   p=[y-age for y,age,c,e,ok,new in d['phase']['events'] if e==eng and ok and not new and age<16383 and v[0][0]+10000<y-age<v[-1][1]-10000]
   result.append((len(p),*[sum(any(abs(a+dx-t)<=250 for t in ts) for a in p) for dx in (-4000,0,4000)]))
  print(name,k,labels[k],len(ts),round((v[-1][3]-v[0][3])/1000),*result)
