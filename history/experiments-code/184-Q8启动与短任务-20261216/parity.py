import json,sys,collections
last=None
for n in sys.argv[1:]:
 d=json.load(open(n+'.json'))
 assert not d['issues'] and not d['rare']['faultCount'] and d['session']=='B40B7B7F-7BBB-456D-8CAF-8BD5C9D875B1'
 q=d['q8']
 assert all(b[0]==a[0]+1 for a,b in zip(q,q[1:]))
 assert last is None or last<q[-1][0]
 last=q[-1][0]
 begin=max(q[0][1],d['phase']['events'][0][0])+10000
 end=min(q[-1][1],d['phase']['snapshot_ns']//1000)-10000
 assert begin<end
 q3=collections.Counter((t,age if age<2047 else None,cost if cost<63 else None,changed) for t,age,cost,eng,done,changed in d['phase']['events'] if eng=='rcs' and done and begin<t<end and age)
 q8=collections.Counter((t,age,cost,changed) for _,t,age,cost,changed in q if begin<t<end)
 print(n,'seq',q[0][0],q[-1][0],'q3',sum(q3.values()),'unmatched',sum((q3-q8).values()),'extra',sum((q8-q3).values()),'changed',sum(s for _,_,_,_,s in q))
 assert not q3-q8
