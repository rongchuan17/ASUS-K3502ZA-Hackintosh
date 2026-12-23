from recover import *
import statistics as st
for low,high in [(16383,30000),(30000,50001),(50001,4194303)]:
 r=sorted((t-u,t) for t,e,u in data if e==0 and low<=u<high)
 print(low,len(r))
 for shift in [-100000,-50000,0,50000,100000]:
  x=[max([0]+[min(b,t+shift)-max(a,t-u+shift) for t,e,u in data if e==1])/(b-a) for a,b in r]
  print(shift,round(st.median(x),3),sum(p>.5 for p in x),sum(p>0 for p in x))
