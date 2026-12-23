from watch import *
base=root.parent
def files(prefix,names):
 p=next(base.glob(prefix+'-v9be2*'))/'证据'
 return [p/name for name in names.split()]
cases=[('08:01:20','08:06:38',files('31','fault-events.log followup.log reboot-events.log'),28,'08:02:29.197'),('08:36:45','08:41:39',files('34','second.log'),27,'08:37:26.848'),('12:54:00','13:13:19',files('40','status.log window.log after.log'),28,'12:59:30.805')]
def run():
 results=[]
 for lo,hi,paths,index,expected in cases:
  plan=Plan();rows=[];seen=set();events=[]
  for p in paths:
   for s in p.read_text().splitlines():
    if s.startswith('2026-12-15 ') and lo<=s[11:23]<hi:
     x=parse(s)
     if x and x not in seen:seen.add(x);rows.append(x)
  for e in sorted(rows,key=lambda z:z[0]):
   tag=plan.event(*e)
   if tag:events.append([tag,str(e[0])[11:23],e[1]])
  assert next(y for x,y,z in events if x.endswith('-repeat-'+str(index)))==expected
  results.append(dict(start=lo,source={p.name:hashfile(p) for p in paths},unique=len(rows),events=events))
  print(lo,len(rows),events[:7],events[-1])
 assert any(x.endswith('-31') for x,y,z in events) and any(x.endswith('-28') for x,y,z in events)
 p=Plan();stamp=dt.datetime(2026,12,15)
 for i in range(128):
  p.event(stamp+dt.timedelta(seconds=5*i),'Skipped',i%64)
 assert p.n==24
 (root/'证据/replay.json').write_text(json.dumps(results,indent=2))
if __name__=='__main__':run()
