import os,subprocess as sp,re,pathlib,time,sys
P=pathlib.Path
os.chdir(P(__file__).resolve().parents[1])
d=P('证据')/sys.argv[1];d.mkdir()
def check():
 t=sp.check_output(['ioreg','-lw0'],text=True,errors='replace')
 vals=dict(re.findall(r'"(xe-[^"]+)" = (\d+)',t))
 assert vals['xe-gpu-reset-diag-count']=='0'
 with (d/"metrics.txt").open("a") as log:print(time.time(),{k:v for k,v in vals.items() if "rb-submits" in k or "reset-diag-count" in k or "rcs-q-" in k},file=log)
 print({k:v for k,v in vals.items() if 'rb-submits' in k or 'reset-diag-count' in k},flush=True)
def test(i,v,mode,*args):
 lib='/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib' if v=='A' else str(P('候选/libv9mtlinitfix.dylib').resolve())
 prefix=d/f'{i}{v}{mode}'
 e=dict(os.environ,V9MTL_INITFIX_LOG='1',V9MTL_INITFIX_DISABLE='1',DYLD_INSERT_LIBRARIES=lib,V9MTL_STATS_PATH=lib,OUTFILE=str(prefix)+'.bin')
 e['V9MTL_V430_FORCE' if v=='A' else 'V9MTL_V432_FORCE']='1'
 if mode=='colors':e['V9MTL_RESOLVE_HEAP']='1'
 r=sp.run(['工具/frames' if mode=='frames' else str(next(P('..').glob(('47-*' if mode=='colors' else '48-*')+'/工具/'+mode))),*args],env=e,capture_output=True,text=True,timeout=40)
 prefix.with_suffix('.log').write_text(r.stdout+r.stderr)
 print(prefix,r.returncode,r.stdout.strip(),flush=True)
 assert re.findall(r'v9mtlinitfix (v[0-9.]+):[^ ]+ pid=\d+\] installed hooks',r.stderr)==[('v4.30' if v=='A' else 'v4.33')],r.stderr[:400]
 assert r.returncode==0 or (mode=='eight' and r.returncode==11 and 'wrong=0' in r.stdout and 'errors=0' in r.stdout and 'active=0 pending=0' in r.stdout and 'oom=0' in r.stdout and 'tmo=0 active' not in r.stdout)
from concurrent.futures import ThreadPoolExecutor
def run(i,v,mode,*args):
 start=time.monotonic_ns()
 test(i,v,mode,*args)
 return start,time.monotonic_ns()
with ThreadPoolExecutor(2) as pool:
 for i,v in enumerate('ABBA'):
  check()
  task=pool.submit(run,i,v,'eight','8','180')
  time.sleep(.45)
  f=run(i,v,'frames','pace120','210')
  t=task.result()
  with (d/'overlap.txt').open('a') as out: print(i,v,t,f,file=out)
  time.sleep(1)
 check()
