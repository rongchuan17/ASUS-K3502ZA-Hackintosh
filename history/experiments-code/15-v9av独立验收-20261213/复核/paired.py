from pathlib import Path
import subprocess as sp,time,json,sys
f=Path(__file__).resolve().parent;e=f.parent/'证据';z=Path(sys.argv[1])
t,=(f.parents[1]/'07-增量诊断').glob('20261213-v9au-*/tests')
for name in ['test_coreanimation','test_gpu_dependencies','test_presentation_style']:
 p=sp.run([t/name],text=True,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=55)
 (e/(name+'.txt')).write_text(p.stdout)
 print(name,p.returncode,flush=True)
start=time.monotonic()
worker=sp.Popen([t/'suite','--worker','15'],stdout=sp.PIPE,stderr=sp.STDOUT,text=True)
try:
 time.sleep(.6)
 a=time.monotonic()
 p=sp.run([z/'vt_v2_v3_verify'],text=True,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=45)
 b=time.monotonic()
 active=worker.poll() is None
 (e/'vt-parallel.txt').write_text(p.stdout)
 w=worker.communicate(timeout=25)[0]
 print('parallel',p.returncode,'worker',worker.returncode,'still_running_at_VT_end',active,'VTsec',round(b-a,3),'workerSec',round(time.monotonic()-start,3),w.strip(),flush=True)
finally:
 if worker.poll() is None:worker.terminate();worker.wait()
