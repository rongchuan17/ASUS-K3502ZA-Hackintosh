from pathlib import Path
import subprocess as sp,os,time
exec(next(Path('..').glob('109-*/retry.py')).read_text().split('def test(')[0])
check('smoke-before')
for _ in range(45):
 if temp()<=76:break
 time.sleep(1)
else:raise RuntimeError('hot')
assert not Path('smoke.bin').exists()
try:
 with sp.Popen(['./order','1','8'],env=dict(os.environ,PAIR_EVENT='1',OUTFILE='smoke.bin',V9MTL_INITFIX_LOG='1'),stdout=sp.PIPE,stderr=sp.STDOUT,text=True) as p:
  start=time.monotonic();temps=[]
  while p.poll() is None:
   temps.append(temp())
   if temps[-1]>=95 or time.monotonic()-start>10:p.terminate();break
   time.sleep(.05)
  out=p.communicate(timeout=4)[0];Path('smoke.txt').write_text(out)
  print(p.returncode,temps,out[-400:])
  assert not p.returncode and 'v4.34' in out and 'checked=16 errors=0 wrong=0' in out
finally:
 time.sleep(1.4);check('smoke-after')
