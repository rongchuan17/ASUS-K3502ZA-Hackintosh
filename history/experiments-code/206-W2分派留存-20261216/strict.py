from joint import *
j=extract(d);c=j['ccs'];q=d['q6']['rows']
lo=max(q[0][1]+70,min(i for i,jj,_ in c));hi=min(q[-1][1]-70,max(jj for i,jj,_ in c))
v=collections.defaultdict(list)
for x,y,cb in j['rcs']:
 if not lo<=x<y<=hi:continue
 sel=[z for z in q if abs(z[1]-x)<=20]
 if len(sel)!=1:continue
 h=[row for row in d["q8"] if row[1]==y and not row[4]]
 if len(h)!=1 or h[0][0]!=sel[0][0]:continue
 _,_,tier,bit,*_=sel[0]
 at=[(s,t) for s,t,k in c if s<=x<t]
 if not at:continue
 (s,t),=at;delta=y-t
 v[tier,bit].append((x,t-s,t-x,y-x,delta,cb))
for key,r in sorted(v.items()):
 print(key,len(r),'close',sum(abs(z[4])<=100 for z in r),'early',sum(z[4]<-100 for z in r),'late>2ms',sum(z[4]>2000 for z in r))
 if key==(0,1):
  print('offsets',sorted(z[4] for z in r))
  for f in [lambda z:abs(z[4])<=100,lambda z:z[4]>2000,lambda z:z[4]<-100]:
   a=[z for z in r if f(z)]
   if a:print('n,med CCS age,remaining,RCS age,offset,callback',len(a),*[median(i) for i in list(zip(*a))[1:]])
