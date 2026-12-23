from pathlib import Path
import json,sys,datetime,hashlib
o=Path(__file__).resolve().parents[1];e=o/'证据';base=o.parent/'07-增量诊断'
a=next(base.glob('20261214-v9bd-WA*'))
sys.path.insert(0,str(a/'deploy'))
import verify_v9bd_post_reboot as v
out=e/'native'
out.mkdir()
boot=json.loads((e/'start.json').read_text())['runtime_details']['boot_session']
def note(*x):print(datetime.datetime.now().isoformat(),*x,flush=True)
def check(tag):
 z=v.sample_ioreg_v9bd()
 c={k:z.get(k) for k in v.d.CRITICAL_ZERO_KEYS}
 with (out/'checks.jsonl').open('a') as w:w.write(json.dumps(dict(time=datetime.datetime.now().isoformat(),tag=tag,health=c))+'\n')
 if any(x!=0 for x in c.values()) or z.get('xe-wa-boot-stage')!=1:raise RuntimeError(c)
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
 return r
def extra_record(session):
 if session!=boot:raise RuntimeError('boot changed')
 check('extra')
 note('P203 and P104',sha(v.P203_BIN),sha(v.GEN4Q_BIN))
 r=extra(session)
 (out/'extras.json').write_text(json.dumps(r,indent=2))
 note('extra',r['all_passed']);check('extra end')
 return r
def cadence(directory,tag,load,**kwargs):
 check(tag)
 note(tag,'start')
 r=cad(directory,tag,load,**kwargs)
 (out/(tag+'.json')).write_text(json.dumps(r[0],indent=2))
 note(tag,r[0].get('hit_expected_pct'),r[0].get('host_lag_p99_ms'))
 check(tag+' end')
 return r
v._run_step=record;v.run_part_a_extra=extra_record;v.dc.run_cadence_round=cadence
sys.argv=[sys.argv[0],'--out-dir',str(out)]
note('probe and worker',sha(v.dc.PROBE),sha(v.dc.WORKER))
check('start')
sys.exit(v.main())
