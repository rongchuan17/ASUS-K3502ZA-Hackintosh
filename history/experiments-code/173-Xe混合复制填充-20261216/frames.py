import statistics as st,sys
for v in 'bx':
 allg=[];pre=post=total=0
 for k in sys.argv[1:]:
  n=v+k
  rows=[list(map(float,l.split())) for l in open(n+'.panel')]
  assert all(r[6]==4 for r in rows)
  times=sorted(set(r[5]*1e9 for r in rows if r[5]>0))
  starts=[int(l.split()[7]) for l in open(n+'.txt')]
  assert len(starts)==20 and times[0]<starts[0]-20000000 and times[-1]>starts[-1]+50000000
  gaps=[(a+8333333,b-a) for a,b in zip(times,times[1:])]
  assert 8e6<st.median(g for _,g in gaps)<8.7e6
  for t in starts[1:]:
   pre+=sum(t-20000000<=a<t and dt>12500000 for a,dt in gaps)
   post+=sum(t<=a<t+50000000 and dt>12500000 for a,dt in gaps)
  start=starts[0]
  window=[dt for a,dt in gaps if start<=a<start+1300000000]
  count=sum(start<=a<start+1300000000 for a in times)
  total+=count
  print(n,count,len(window),sum(dt>12500000 for dt in window))
  allg.extend(window)
 print(v,'before',pre,'after',post,'fps approx',total/1.3/len(sys.argv[1:]),'late',sum(g>12500000 for g in allg))
