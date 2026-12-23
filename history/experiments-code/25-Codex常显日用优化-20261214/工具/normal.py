from daily import *
out=e/'daily-use';out.mkdir()
save(out/'before.json',checked())
with (out/'front.log').open('x') as a,(out/'day.jsonl').open('x') as b:
 focus=sp.Popen([str(f/'focus'),'65'],stdout=a)
 try:
  sp.run([str(f/'meter'),'60'],stdout=b,timeout=72,check=True)
 finally:
  if focus.poll() is None:focus.terminate()
  focus.wait(timeout=5)
save(out/'after.json',checked())
data=read(out/'day.jsonl')
timing=[(float(s),who) for s,who in [x.split() for x in (out/'front.log').read_text().splitlines()]]
groups={}
for a,b in zip(data,data[1:]):
 m=report([a,b])
 w=min(timing,key=lambda x:abs(x[0]-b['wall']))[1]
 category='recent' if b['idle']<=2 else 'idle'
 groups.setdefault(w+'-'+category,[]).append(m)
for k,items in groups.items():
 print(k,len(items),{key:round(sum(i[key] for i in items)/len(items),3) for key in ('rcs','bcs','pkg','ia','gt','codex','meter_pct')})
z=report(data)
print('total',z)
save(out/'summary.json',dict(summary=z,sections=groups))
