"""After a manual boot only. Refuse the old session or an unexpected kernel."""
import daily,baseline,audit,scaling,latency,runpy,plistlib,observe
from daily import *
from efiplan import verify,src,B
original=e;job=original/'post'/datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
uid='F38D7AF9-ACA9-3F70-8AF6-497AB42EAB39'
tag='v9be2-rcs-bounded-restore'
def state():
 verify(src,B)
 install=v.d.cmd_verify_post_reboot(Path('/'),check_runtime=False,candidate_root=v.V9BC_WORK)
 runtime=v.d.collect_runtime_health(expected_uuid=uid,expected_build_tag=tag)
 health=v.sample_ioreg_v9bc()
 counters=['xe-rcs-q-'+n for n in ['empty-probes','nonempty-calls','multi-record','no-progress','past-tail']]+['xe-bcs-defer-only']
 tree=plistlib.loads(sp.check_output(['/usr/sbin/ioreg','-a','-l','-r','-n','IntelAccelerator'],timeout=15))
 obs={k:v.dc._find_prop(tree,k) for k in counters}
 assert all(isinstance(x,int) for x in obs.values()) and health['xe-wa-boot-fw-ack-mask']==15
 assert install['install_status']=='PASS' and runtime['runtime_status']=='PASS'
 assert runtime['loaded_uuid'].upper()==uid and runtime['build_tag']==tag
 return dict(install_status=install['install_status'],install_details=install['install_details'],runtime_details=runtime,runtime_status=runtime['runtime_status'],ioreg=health,queues=obs,read_at=datetime.datetime.now().astimezone().isoformat())
def main():
 old=json.loads((original/'start.json').read_text())['runtime_details']['boot_session']
 boot=sp.check_output(['/usr/sbin/sysctl','-n','kern.bootsessionuuid'],text=True).strip()
 if not boot or boot==old:raise SystemExit('BLOCKED: original v9bc boot, no load tests started')
 x=state();assert x['runtime_details']['boot_session']==boot
 job.mkdir(parents=True)
 for mod in (daily,baseline,audit,scaling,latency):mod.e=job
 save(job/'start.json',x)
 print('output',job,flush=True)
 try:
  initial=checked();assert initial['mode']==json.loads((original/'bc-wide/native-quiet-r1.conditions.json').read_text())['start']['mode']
  observe.observe(job/'daily')
  a=v.run_part_a_native();save(job/'functional.json',a);assert a['total']==a['passed']==19
  more=v.run_part_a_extra(boot);save(job/'extra.json',more);assert more['all_passed']
  save(job/'before-cadence.json',state())
  baseline.batch('be2-native')
  audit.main()
  for script in ['stages.py','gaps.py','latency.py']:runpy.run_path(str(f/script),run_name='__main__')
  save(job/'after-cadence.json',state())
  p=json.loads((job/'be2-native/series.json').read_text())
  assert len(p)==4 and all(x['valid'] for x in p)
  scaling.test(job/'be2-parallel')
  times=[l.split()[1] for l in (job/'be2-native-focus.log').read_text().splitlines()]
  widths=sorted({(w['width'],w['height']) for r in p for w in r['measurement']['window']})
  group=dict(front={t:times.count(t) for t in set(times)},sizes=widths,comparable=bool(times) and set(times)=={'other'} and widths==[(697,702)])
  save(job/'matched.json',group)
  print('same foreground/geometry as v9bc',group)
  print('native cadence passed',sum(x['passed'] for x in p),'of 4. Check width and front category separately.')
  if not all(x['passed'] for x in p):raise SystemExit(2)
 finally:save(job/'final.json',state())
if __name__=='__main__':main()
