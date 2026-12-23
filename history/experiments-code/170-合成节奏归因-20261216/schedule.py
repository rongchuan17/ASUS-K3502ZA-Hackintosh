import sys,statistics as st
for n in sys.argv[1:]:
 ticks=[float(l.split()[1]) for l in open(n+'.display') if l.startswith('T ')]
 f=[list(map(float,l.split())) for l in open(n+'.panel')]
 lo=ticks[0]+.55;hi=lo+3
 times=[r for r in f if lo<=r[0]<hi]
 assert all(a[0]<b[0] for a,b in zip(times,times[1:]))
 print(n,'ticks',sum(lo<=x<hi for x in ticks),'draws',len(times),'unshown',sum(x[5]<=0 for x in times),'duplicate',len(times)-len(set(x[5] for x in times)),'>8.333ms start',sum(r[1]-r[0]>.008333 for r in times),'median ms',*[round(st.median((r[b]-r[a])*1e3 for r in times),3) for a,b in [(0,1),(1,7),(7,2),(2,8),(8,10),(10,5)]])
