"""Compare the original workload in the same focus category as the preboot run."""
from lib import *
from compare import series
import latency
def runner():
 dest=j/sys.argv[1];dest.mkdir()
 save(dest/'start.json',session())
 daily.e=dest
 check(daily.checked()['mode']==load(e/'bc-wide/native-quiet-r1.conditions.json')['start']['mode'],'mode')
 with (dest/'be2-other-focus.log').open('x') as out:
  proc=sp.Popen([f/'focus','355'],stdout=out)
  try:
   print('ready',flush=True)
   for _ in range(34):
    time.sleep(1)
    lines=(dest/'be2-other-focus.log').read_text().splitlines()
    if len(lines)>=3 and all(x.endswith(' other') for x in lines[-3:]):
     temp=rapl()['temp']
     if temp<=86:break
   else:raise RuntimeError('foreground or temperature not ready')
   print('start',temp,flush=True)
   daily.run('be2-other',['quiet','heavy','heavy','heavy'])
  finally:
   if proc.poll() is None:proc.terminate()
   proc.wait(timeout=6)
 save(dest/'final.json',session())
 check(load(dest/'be2-other/hashes.json')==load(e/'bc-wide/hashes.json'),'probe version')
 x=series(e,'bc-wide','bc');y=series(dest,'be2-other','be2')
 table(dest/'result.csv',x+y)
 for tag,d,group in [('bc',e,'bc-wide'),('be2',dest,'be2-other')]:
  recs=load(d/group/'series.json')
  hz=[m[z]['hz'] for m in recs for z in ('start','end')]
  labels=[x['measurement']['window'] for x in recs]
  print(tag,set(hz),set((w['width'],w['height']) for row in labels for w in row),flush=True)
 print('focus',[(r['chat'],r['other'],r['unknown']) for r in x+y],flush=True)
 print('passed',sum(i['passed'] for i in y),'of 4')
if __name__=='__main__':runner()
