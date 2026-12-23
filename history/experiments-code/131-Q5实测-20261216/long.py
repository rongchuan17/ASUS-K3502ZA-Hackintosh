import collections,json,glob,bisect,statistics as st
matched={};missing=set()
for f in sorted(glob.glob('*.json')):
 if not open(f).read().endswith('}\n'):continue
 d=json.load(open(f));assert not d['issues']
 q=d['choices']['rows'];ticks=[x[1] for x in q]
 assert ticks==sorted(ticks)
 ext={t:u for t,k,u,c in d['rare']['matches'] if k=='rcs'}
 for t,u,c,e,o,z in d['phase']['events']:
  if e!='rcs' or not o or z or c>=4095:continue
  if u==16383:
   if t not in ext:continue
   u=ext[t]
  if not ticks[0]+150<t-u<ticks[-1]:continue
  j=bisect.bisect_right(ticks,t-u)-1
  if not (0<=t-u-ticks[j]<150 and ticks[j-1]<t-u-150 and ticks[j+1]>=t-5):
   missing.add(t);continue
  r=q[j]
  v=(r[2],r[3],u,c,r[4],t-u-r[1],f)
  assert matched.get(t,v)[:-1]==v[:-1]
  matched[t]=v
print(len(matched),len(missing-set(matched)))
for k in sorted(set(x[:2] for x in matched.values())):
 v=[x[2] for x in matched.values() if x[:2]==k]
 print(k,len(v),round(st.median(v)),max(v),sum(x>8333 for x in v),sum(x>12500 for x in v))
for t,v in sorted(matched.items()):
 if v[2]>16383:print(t,v)
