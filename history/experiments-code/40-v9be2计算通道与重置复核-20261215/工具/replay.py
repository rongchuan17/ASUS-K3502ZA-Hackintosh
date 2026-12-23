from fault import *
import runpy
d=next(w.parent.glob('34-v9be2呈现*'))
old=next(w.parent.glob('31-v9be2并发*'))/'证据'
p=d/'工具/guard.py';g=w/'工具/guard40.py'
baseline=runpy.run_path(str(p))['Monitor']
code=p.read_text().replace(' or not self.reset:return',':return').replace("        if (t-self.reset).total_seconds()>180:return\n","")
code=code.replace("        if last and 0<(t-last).total_seconds()<=15:\n","""        if last and 0<(t-last).total_seconds()<=15:
            self.stopped=True
""")
g.write_text(code)
new=runpy.run_path(str(g))['Monitor']
def replay(cls,boot,lines):
 obj=cls(boot);ev=[val for s in lines if (val:=obj.feed(boot,s))]
 match=[z for z in ev if z['event']=='recurring_compute_timeout']
 return (match[0]['time'][11:] if match else None,len(match),obj.stopped)
def test():
 boots=[x['boot'] for x in json.loads((d/'证据/incidents.json').read_text())['incidents']]+[(a/'boot.txt').read_text().splitlines()[0].split()[-1]]
 out=[]
 for i,(lo,hi,files) in enumerate([('08:01:20','08:06:38',[old/z for z in ['fault-events.log','followup.log','reboot-events.log']]),('08:36:45','08:41:39',[d/'证据/second.log']),('12:54:00','13:13:19',[a/'status.log',a/'window.log',a/'after.log'])]):
  rows=sorted([l for f in files for l in f.read_text().splitlines() if l.startswith('2026-12-15 ') and lo<=l[11:23]<hi],key=lambda x:x[:23])
  b=boots[i];v0=replay(baseline,b,rows);v1=replay(new,b,rows)
  check(v1[0]==['08:02:29.197','08:37:26.848','12:59:30.805'][i] and v1[2],'first')
  if i==2:
   check(v0[0]==None and v1[1]==124,'miss')
   check(replay(new,b,[l for l in rows if l[11:23]>='12:59:15'])==v1,'no earlier reset')
  out.append(dict(start=lo,old=v0,new=v1))
 def line(time,ch=28,typ=2):
  return f'2026-12-15 10:00:{time}.000 F  kernel[0:907] (IOAcceleratorFamily2) GPURestartSkipped stampIdx={ch} type={typ}'
 for alt in (line('00'),line('16'),line('02',27),line('02',28,1),line('05',32)):
  check(replay(new,'A',[line('00'),alt])==(None,0,False),'false alert')
 for t,bid in [('01','B'),('00','A')]:
  obj=new('A');obj.feed('A',line('01'))
  try:obj.feed(bid,line(t))
  except ValueError:continue
  raise ValueError('session or time')
 print(out);save('alerts.json',out)
if __name__=='__main__':test()
