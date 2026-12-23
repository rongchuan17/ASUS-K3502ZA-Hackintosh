import sys,json,collections,statistics as st
tot=collections.defaultdict(list)
for n in sys.argv[1:]:
 start,order=open(n+'.plan').read().split();start=int(start)/1000
 d=json.load(open(n+'-after.json'))
 events=d['phase']['events'];waits=d['trace']['intervals_us']
 assert events[0][0]<=start and waits[0][0]<=start and d['trace']['snapshot_ns']/1000>start+3360000
 for i,v in enumerate(order):
  t=start+560000*i
  w=[(b-a,e) for a,b,e,s in waits if t<=b<t+490000]
  p=[(age,cost,e) for a,age,cost,e,done,changed in events if done and t<=a<t+490000]
  totals=[sum(e==eng for _,e in w) for eng in ('rcs','ccs','bcs')]
  print(n,i,v,*totals,max([a for a,e in w] or [0]))
  tot[v].append((totals,p,w))
for v,rows in tot.items():
 counts,p,w=zip(*rows)
 print(v,'>=3ms',list(map(sum,zip(*counts))))
 for eng in ('rcs','ccs','bcs'):
  a=[dt for dt,e in sum(w,[]) if e==eng]
  b=[cost for age,cost,e in sum(p,[]) if e==eng]
  if a:print(eng, 'median,max,>=8.33',st.median(a),max(a),sum(x>=8333 for x in a),'callback cost median/max', (st.median(b),max(b)) if b else None)
