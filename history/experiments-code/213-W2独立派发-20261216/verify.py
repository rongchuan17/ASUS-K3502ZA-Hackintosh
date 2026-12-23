from spans import *
assert sorted(rows)==list(range(4)) and len(complete)==4 and len(csbs)==13
assert len(cb)==28 and all(len(c)==1 for i,m,c,r,q in csbs)
assert 'thermal stop' in Path(prefix+'.log').read_text()
assert [v[0] for v in csbs]==list(range(-1,12))
guard('-after')
v=json.load(open("verify.json"))
assert not v['issues'] and not v['w2'] and v['session']==ref['session'] and not v['rare']['faultCount']
assert v['counters']['perf-rb-submits-ccs']-guard('-before')['counters']['perf-rb-submits-ccs']==14
for k,z in ref['counters'].items():
 if k.startswith(('csb-','bcs5-')) or 'wait-timeout' in k:assert v['counters'][k]==z
assert all(r[m][-1]==0 for r in complete for m in r)
for j,(i,m,c,r,q) in enumerate(csbs):
 assert r and len(c)==1
 if i<1:continue
 for engine,expected in [(1,4295080472),(0,4295080471)]:
  h=[z for z in (c if engine else r) if z[0]==(1999 if engine else 1996)]
  assert len(h)==1
  _,a,b=h[0]
  ok=[k for k,t,u in q if -50<=a-t<=1000 and abs(b-a-u)<=500]
  if not engine and ok:print("negative control RCS mislabeled by CCS rule",i,ok)
  if engine:assert not ok or ok==[expected]
  if engine:print('heldout',i,ok)
for i,m,c,r,q in csbs:
 s,t=c[0][1:]
 events_i=events(prefix+str(i)+'.slice')
 x=timings[i][3]/1000
 for a,b,h in jobs(events_i[0]):
  if h==7 and a<x+t and b>x+s:
   print('windowserver-like overlap',i,m,round(a-x-s),round(b-a),round(b-x-t))
for m in [0,1,2]:
 z=[(timings[i][5]-timings[i][3],timings[i][6]-timings[i][3]) for i,mode,c,r,q in csbs if mode==m and i>=0]
 print('commit-only',m,[round(median(g)/1000) for g in zip(*z)])
print('validated partial only')
