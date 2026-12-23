import subprocess as sp,sys,os,time,json,tempfile,datetime
from pathlib import Path
f=Path(__file__).resolve().parent;e=f.parent/'证据'
env={k:v for k,v in os.environ.items() if not k.startswith(('V9','DYLD_'))}
env['V9MTL_STATS_PATH']='/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib'
def snap(name):
 d=json.loads(sp.check_output([sys.executable,'-B',f/'live.py']))
 (e/(name+'.json')).write_text(json.dumps(d,indent=2))
 assert '10:37:51' in d['boot'] and d['gpu']['xe-rec-resets']==0 and d['gpu']['xe-wake-timeout-count']==0
with tempfile.TemporaryDirectory() as wd:
 exe=Path(wd)/'pair'
 sp.run(['clang++','-std=c++17','-fobjc-arc','-O2','-Wno-deprecated-declarations',f/'pair.mm','-o',exe]+sum([['-framework',s] for s in 'Foundation Metal CoreVideo CoreImage IOSurface VideoToolbox OpenGL CoreMedia QuartzCore'.split()],[]),check=True)
 print('compiled',flush=True)
 for i in range(170):
  if (e/'end-state.txt').is_file() and 'epoch ' in (e/'end-state.txt').read_text():break
  time.sleep(8)
 else:raise RuntimeError('extra stage incomplete')
 snap('pre-pair')
 for i,k in enumerate([1,0,0,1]):
  en=dict(env)
  if not k:en['V9MTL_MQ_PACE']='0'
  print(datetime.datetime.now().isoformat(),'pace',k,flush=True)
  with (e/f'worker-{i}.txt').open('w') as w,(e/f'foreground-{i}.txt').open('w') as g:
   a=sp.Popen([exe,'worker'],env=en,stdout=w,stderr=sp.STDOUT)
   b=sp.Popen([exe],env=en,stdout=g,stderr=sp.STDOUT)
   print(a.wait(timeout=45),b.wait(timeout=45),flush=True)
  for n in ['foreground','worker']:
   print(n,(e/f'{n}-{i}.txt').read_text().splitlines()[-4:],flush=True)
  time.sleep(1)
 snap('end')
