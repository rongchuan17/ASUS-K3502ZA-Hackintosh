import bisect,statistics as st
exec(open('light.py').read().replace('for n in sys.argv[1:]:','for n in ["paired"]:').replace('events={}','events={};hist={}').replace("  for x in q['rows']:","  for T,U,C,E,OK,NEW in p['events']:\n   if OK and not NEW and E=='rcs' and U<16383 and C<4095 and T-U>=start:hist[T]=U\n  for x in q['rows']:"))
clocks=[(int(t)//1000,int(f),int(b)) for t,f,b in map(str.split,open('clock.log'))]
ticks=[r[0] for r in clocks]
sel=sorted(rows.values());ts=[r[1] for r in sel]
matched=collections.defaultdict(list)
for T,U in hist.items():
 t=T-U;j=bisect.bisect_right(ts,t)-1
 if not 0<j<len(ts)-1 or not 0<=t-ts[j]<150 or ts[j-1]>t-150 or ts[j+1]<T-5:continue
 i=bisect.bisect_right(ticks,t)-1;k=bisect.bisect_left(ticks,T)
 if i<0 or k>=len(ticks) or ticks[k]-ticks[i]>30000:continue
 floors=set(x[1] for x in clocks[i:k+1])
 if len(floors)!=1:continue
 matched[tuple(sel[j][2:4])+(floors.pop(),)].append(U)
for key,v in sorted(matched.items()):print(key,len(v),min(v),st.median(v),max(v),sum(x>=5000 for x in v))
