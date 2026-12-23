from daily import *
def sample(name):
 p=e/(name+'.jsonl')
 with p.open('x') as fp:sp.run([str(f/'meter'),'12'],stdout=fp,check=True,timeout=19)
 q=report(read(p));print(name,q,flush=True)
 if not q['health'] or not all(q['window']):raise RuntimeError(name)
def side(label,loads):
 checked()
 sample(label+'-pre')
 with (e/(label+'-focus.log')).open('x') as fp:
  panel=sp.Popen([str(f/'foreground'),str(30+sum(35 if t=='quiet' else 45 for t in loads))],stdout=fp)
  try:
   time.sleep(3)
   if panel.poll() is not None:raise RuntimeError(('reference unavailable',panel.returncode))
   sample(label+'-side')
   if not all(s.endswith(' reference') for s in (e/(label+'-focus.log')).read_text().splitlines()[-8:]):raise RuntimeError('not in foreground')
   run(label,loads)
  finally:
   if panel.poll() is None:panel.terminate()
   panel.wait(timeout=5)
 time.sleep(3);sample(label+'-post')
if __name__=='__main__':side('sidepilot',['quiet','heavy'])
