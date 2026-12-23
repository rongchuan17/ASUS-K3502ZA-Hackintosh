from pathlib import Path
import subprocess as sp,time,sys,os,json,datetime,re
f=Path(__file__).resolve().parent;e=f.parent/'证据';z=Path(sys.argv[1]);u,=(f.parents[1]/'07-增量诊断').glob('20261213-v9au-*/tests')
env={k:v for k,v in os.environ.items() if not k.startswith(('DYLD_', 'V9'))}
for nr,(mode,active) in enumerate([(0,False),(0,True),(3,True),(3,False),(3,False),(3,True),(3,False),(3,True)]):
 name=f"fresh-{nr}-m{mode}-"+('full' if active else 'alone')
 d=dict(name=name,wall=datetime.datetime.now().astimezone().isoformat())
 t=time.monotonic();bg=None
 try:
  if active:
   bg=sp.Popen([u/'suite','--worker','33'],text=True,stdout=sp.PIPE,stderr=sp.STDOUT,env=env)
   time.sleep(.9)
  start=time.monotonic()
  r=sp.run([z/'cadence_probe_v2','3','0','30',str(mode)],text=True,capture_output=True,timeout=57,env=env)
  d.update(rc=r.returncode,probe_sec=time.monotonic()-start,probe_start=start-t,worker_still_live=(bg.poll() is None) if bg else None,stderr=r.stderr[:230])
  (e/(name+'.csv')).write_text(r.stdout)
  print([l for l in r.stdout.splitlines() if l.startswith('# CADENCE')],flush=True)
  if bg:
   text=bg.communicate(timeout=12)[0];d.update(worker_rc=bg.returncode,worker_sec=time.monotonic()-t,worker=text[-160:])
   assert bg.returncode==0 and d['worker_still_live'] and re.search('frames=[1-9]',text)
  assert r.returncode==0 and '# CADENCE_SUMMARY' in r.stdout
 finally:
  if bg and bg.poll() is None:bg.terminate();bg.wait()
  print(d,flush=True)
  with (e/'d1.jsonl').open('a') as file:print(json.dumps(d),file=file)
 time.sleep(1)
