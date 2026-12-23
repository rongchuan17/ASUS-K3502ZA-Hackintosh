from pathlib import Path
import json,sys,datetime,hashlib
o=Path(__file__).resolve().parents[1];e=o/'证据';base=o.parent/'07-增量诊断'
a=next(base.glob('20261214-v9bc-重启*'))
import types
p=a/'verify_v9bc_post_reboot.py'
prev=json.loads((next(o.parent.glob('22-v9bd*'))/'post-reboot-verify.json').read_text())['boot_session']
source=p.read_text().replace('87308E8C-B333-4FE4-A938-8C1BB9252CA5',prev)
v=types.ModuleType('bc_runner');v.__file__=str(p)
exec(compile(source,str(p),'exec'),v.__dict__)
v.PRE_REBOOT_SESSIONS.add('87308E8C-B333-4FE4-A938-8C1BB9252CA5')

out=e/'native'
out.mkdir()
boot=json.loads((e/'start.json').read_text())['runtime_details']['boot_session']
if boot==prev or json.loads((e/'start.json').read_text())['runtime_status']!='PASS':raise RuntimeError('unexpected session')
def note(*x):print(datetime.datetime.now().isoformat(),*x,flush=True)
def check(tag):
 z=v.sample_ioreg_v9bc()
 c={k:z.get(k) for k in v.d.CRITICAL_ZERO_KEYS}
 with (out/'checks.jsonl').open('a') as w:w.write(json.dumps(dict(time=datetime.datetime.now().isoformat(),tag=tag,health=c))+'\n')
 if any(x!=0 for x in c.values()) or z.get('xe-wa-boot-fw-ack-mask')!=15:raise RuntimeError(c)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def envcheck(env):
 if any(k.startswith('DYLD_') or k.startswith('V9') and k!='V9MTL_STATS_PATH' for k in env):raise RuntimeError('variant environment')
step=v._run_step
extra=v.run_part_a_extra
cad=v.dc.run_cadence_round
def record(name,cmd,env,timeout=120):
 check(name);envcheck(env)
 r=step(name,cmd,env,timeout)
 (out/(name.replace(':','-')+'.log')).write_text(r['output'])
 note(name,r['rc'],sha(cmd[0]))
 check(name+' end')
 if r['rc']!=0:raise RuntimeError(name)
 return r
def extra_record(session):
 if session!=boot:raise RuntimeError('boot changed')
 check('extra')
 note('P203 and P104',sha(v.P203_BIN),sha(v.GEN4Q_BIN))
 r=extra(session)
 (out/'extras.json').write_text(json.dumps(r,indent=2))
 note('extra',r['all_passed']);check('extra end')
 if not r['all_passed']:raise RuntimeError('extra')
 return r
def cadence(directory,tag,load,**kwargs):
 check(tag)
 note(tag,'start')
 r=cad(directory,tag,load,**kwargs)
 (out/(tag+'.json')).write_text(json.dumps(r[0],indent=2))
 note(tag,r[0].get('hit_expected_pct'),r[0].get('host_lag_p99_ms'))
 check(tag+' end')
 return r
original=v.run_part_a_native
def part_a():
 ar=original()
 (out/'part_a.json').write_text(json.dumps(ar,indent=2))
 if ar['passed']!=19 or ar['failures']:raise RuntimeError('Part A')
 return ar
v.run_part_a_native=part_a
v._run_step=record;v.run_part_a_extra=extra_record;v.dc.run_cadence_round=cadence
sys.argv=[sys.argv[0],'--out-dir',str(out)]
note('probe and worker',sha(v.dc.PROBE),sha(v.dc.WORKER))
check('start')
sys.exit(v.main())
