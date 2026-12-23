from point import *
from stats import stats,read
control=str(f/'windows')
def state():
 return list(map(int,get(control,pid).split()))
def act(op):
 rc=sp.run([control,pid,op],timeout=8).returncode
 time.sleep(1)
 print(op,rc,state(),flush=True)
def restore():
 if state()[0]:
  act('show')
  if wasFront and state()[1]==0:act('front')
def layout():
 return get(control).decode().splitlines()
if __name__=='__main__':
 raise SystemExit('历史对照已结束。保留代码以供核查，已停用直接执行。')
 print(layout()[:6],flush=True)
 pid=next(l.split()[0] for l in layout()[1:] if l.endswith(' com.openai.codex'))
 hidden,wasFront=state()
 if hidden:raise RuntimeError('already hidden')
 try:
  for i,(hide,secs) in enumerate([(0,16),(1,24),(0,16),(1,24)]):
   if hide:act('hide')
   elif i:restore()
   if state()[0]!=hide:raise RuntimeError('cannot change visibility')
   time.sleep(3)
   p=e/f'ab{i}.jsonl'
   series(secs,p)
   print(i,state(),layout()[:4],stats(read(p)),flush=True)
   if state()[0]!=hide:break
 finally:restore()
