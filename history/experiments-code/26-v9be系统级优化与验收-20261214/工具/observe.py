import daily,sys,datetime,json,subprocess as sp,time
from daily import f,e,read,report,save
def observe(dest):
 dest.mkdir()
 with (dest/'focus.log').open('x') as focus,(dest/'meter.jsonl').open('x') as meter:
  p=sp.Popen([str(f/'focus'),'32'],stdout=focus)
  try:
   sp.run([str(f/'meter'),'30'],stdout=meter,check=True,timeout=41)
   assert p.wait(timeout=10)==0
  finally:
   if p.poll() is None:p.terminate();p.wait(timeout=3)
 a=report(read(dest/'meter.jsonl'));a['front']={}
 for line in (dest/'focus.log').read_text().splitlines():
  k=line.split()[1];a['front'][k]=a['front'].get(k,0)+1
 save(dest/'summary.json',a)
 print(a['front'],a['window'][0],a['pkg'],a['temp'],a['rcs'],a['bcs'],a['health'])
if __name__=='__main__':
 daily.checked();observe(e/'bc-daily');daily.checked()
