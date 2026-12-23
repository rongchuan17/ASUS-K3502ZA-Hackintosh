import sys,glob,json,struct,statistics as st
sys.path.insert(0,glob.glob('../130-*')[0])
import decode,decode3,decode4,decode5
r=open('light.bin','rb')
t=[];seen=set();events={};before=None
for i in range(20):
 a,=struct.unpack('<Q',r.read(8))
 wait=decode.decode(r.read(517*8));phase=decode3.decode(r.read(1032*8))
 rare=decode4.decode(r.read(642*8),phase);q=decode5.decode(r.read(2051*8))
 b,=struct.unpack('<Q',r.read(8))
 t.append((b-a)//1000)
 print(i,t[-1],q['now'],a//1000-q['now'],q['count'],rare['faultCount'],rare['longCount'])
 if not i:before=q['now']
 for row in q['rows']:
  if row[1]>before:seen.add(tuple(row))
 for y,e,u,c in rare['matches']:
  if y-u>before:events[y,e]=u
print('read us',min(t),st.median(t),max(t),'unique',len(seen),'remains',sum(v[6] for v in seen),'long',len(events),'max',max(events.values(),default=0))
print(sorted(events.items(),key=lambda x:-x[1])[:6])
