import sys,glob,struct,collections
sys.path.insert(0,glob.glob('../135-*')[0])
import decode,decode3,decode4,decode5,gtdecode
for n in sys.argv[1:]:
 r=open(n+'.bin','rb');events={};rows={};wait=set()
 for i in range(12):
  a,=struct.unpack('<Q',r.read(8))
  w=decode.decode(r.read(517*8));p=decode3.decode(r.read(1032*8));z=decode4.decode(r.read(642*8),p);q=decode5.decode(r.read(2051*8));g=gtdecode.decode(r.read(261*8))
  b,=struct.unpack('<Q',r.read(8))
  if i==0:start=q['now']
  print(i,q['now'],z['faultCount'],z['longCount'],*[g[k] for k in ('decisions','heavy','drops','changed')])
  for x in q['rows']:
   if x[1]>=start:rows[x[0]]=x
  for x in w['intervals_us']:
   if x[0]>=start:wait.add(tuple(x))
  for t,e,u,c in z['matches']:
   if t>start:events[t,e]=u
 print('long',len(events),sorted(events.items(),key=lambda x:-x[1])[:5])
 print('q',len(rows),collections.Counter(tuple(v[2:4]) for v in rows.values()).most_common(8))
 print('wait',collections.Counter(x[2] for x in wait),max([b-a for a,b,*_ in wait]+[0]))
