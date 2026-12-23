from join import *
exec(open('delay.py').read().split('for f,i')[0])
counts=collections.Counter();groups=collections.defaultdict(list)
for f,i,late,x,s,c,e,p,u,d in windows():
 if s-x>=8333:continue
 matches=[(t,age,cost) for t,age,cost,eng,done,changed in d['phase']['events'] if eng=='rcs' and done and not changed and age<16383 and -800<=t-age-s<=300]
 if len(matches)!=1:continue
 t,age,cost=matches[0]
 a=[(m-t,b,tier) for _,m,tier,b,r,*_ in p if r=='attempt' and -100<m-t<c-t+200]
 counts[(late,len(a))]+=1
 if a:groups[late].append((a[0][0],a[-1][0],c-t-a[-1][0],a[-1][1]))
 if late and len(groups[late])<7:print(c-t,a,[(m-t) for _,m,_,_ in u if -100<m-t<c-t+200])
print(counts)
for k,v in groups.items():print(k,[st.median(x) for x in zip(*v)],collections.Counter(r[3] for r in v))
