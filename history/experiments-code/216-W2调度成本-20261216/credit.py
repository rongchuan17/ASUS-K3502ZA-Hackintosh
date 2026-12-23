from joint import *
from statistics import median
import bisect,collections
Q=d['q6']['rows'];P=sorted(r[1] for r in d['q7']['push']['rows']);b={r[0]:r for s in ds for r in s['choices']['rows']}
assert all(j[0]==i[0]+1 for i,j in zip(Q,Q[1:]))
def pushes(x,y):
 return P[bisect.bisect_right(P,x):bisect.bisect_right(P,y)]
print(sys.argv[1],len(Q))
cases=collections.Counter();ages=collections.defaultdict(list);dur=[]
for i,z in enumerate(Q):
 if z[4]!='no_credit_unprobed':continue
 j=i+1
 while j<len(Q) and Q[j][4]=='no_credit_unprobed':j+=1
 if i and Q[i-1][4]=='no_credit_unprobed':continue
 if not i or j>=len(Q) or not(P[0]<Q[i-1][1] and Q[j][1]<P[-1]):continue
 end=Q[j];act=end[2:4]==[0,1]
 cases['windows']+=1
 cases['bypass']+=j-i
 if not act:cases['next '+end[4]]+=1;continue
 prev=Q[i-1];w=pushes(prev[1],z[1]);p=pushes(z[1],end[1])
 dur.append(end[1]-z[1])
 ages[len(w),len(p)].append(end[1]-z[1])
 if len(w)==1 and len(p)==1 and b[z[0]][4]==b[end[0]][4]==1:cases['one each']+=1
 if not p:cases['no intervening push']+=1
 if len(w)>1:cases['multiple before']+=1
print(cases,'next high',len(dur),'age', [min(dur),median(dur),max(dur)] if dur else [],'pushes',[(k,len(v),max(v)) for k,v in ages.items()])
