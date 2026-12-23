from timeline import *
def measure(n):
 v,o,ts,s,d=sample(n+'.ws')
 r=extract(n)
 out=[]
 for x in r:
  t=x['t']
  def nexttime(k):return min([i for i in x[k] if i>=0]+[30000])
  submit=nexttime(2);check=nexttime(5);complete=nexttime(6)
  prev=max([i for i in x[2] if i<0]+[-30000])
  action='prior' if check<submit else 'lateSubmit' if submit>=8333 else 'lateCheck' if check>=8333 else 'early'
  near=[(a-t,b-t,c) for a,b,c in s if abs(a-t-submit)<=500 and submit<30000]
  age=near[0][1] if len(near)==1 else None
  cross=any(a<=t+8333<=b for a,b,c in s)
  out.append((x['long'],action,submit,check,complete,age,cross,prev))
 return out
allrows=[]
for n in sys.argv[1:]:
 rows=measure(n);allrows+=rows
 for flag in (False,True):
  a=[x for x in rows if x[0]==flag]
  print(n,flag,len(a),collections.Counter(x[1] for x in a),sum(x[3]<8333 for x in a),sum(x[6] for x in a))
for flag in (False,True):
 for key in ['all','prior','early','lateSubmit','lateCheck']:
  a=[r for r in allrows if r[0]==flag and (key=='all' or key==r[1])]
  if not a:continue
  print(flag,key,len(a),'medians',*[st.median(r[i] for r in a) for i in [2,3,4]],'cross',sum(r[6] for r in a),'near',sum(r[5]!=None for r in a),'returned by 8333',sum(r[5]!=None and r[5]<8333 for r in a))
