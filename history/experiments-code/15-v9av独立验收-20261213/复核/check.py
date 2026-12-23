from pathlib import Path
import json,datetime,re,statistics as st
e=Path(__file__).resolve().parents[1]/'证据'
def get(s):return json.loads((e/(s+'.json')).read_text())
boot=1797173254
keys=['xe-'+k for k in 'rec-resets gpu-reset-diag-count fwack-timeouts fwack-req-timeouts boot-fw-ack-timeouts wake-timeout-count wake-nonbcs-timeout-count csb-invalid-bank-guards'.split()]
samples={}
for name in 'before after-enc after-base after-multi during-ab after-ab after-pair after-res after-d1 end'.split():
 d=get(name)
 assert str(boot) in d['boot'] and all(d['gpu'][k]==0 for k in keys+['xe-wake-epoch'])
 assert all(d['trace'][k]['next']==0 for k in ['asus-gpu-reset-v1','asus-ui-timeout-v1'])
 samples[name]=[d['time'],len(d['reports_since_boot'])]
t=(e/'report-time.txt').read_text()
dates=[str(datetime.datetime.strptime(s,'%a %b %d %H:%M:%S %Y')) for s in re.findall('Date/Time: +([^\n]+)',t)]
assert len(dates)==3 and max(dates)<'2026-12-13 22:47:34'
assert get('end')['reports_since_boot']==get('deploy-end')['runtime']['reports_since_boot']
assert all(datetime.datetime.strptime(s,'%Y-%m-%d %H:%M:%S').strftime('%Y-%m-%d-%H%M%S') in n for s,n in zip(dates,get('end')['reports_since_boot']))
assert get('epoch')['entries']==0
for name in ['deploy','deploy-end']:
 d=get(name)
 assert d['all_userland_ok'] and d['kext_ok'] and d['runtime']['boot_uuid_match'] and not d['efi_checked']
def ab(s,k,threshold):
 rows=get('ab-'+s+'-v412')['rows']+get('second-'+s+'-v412')['rows']
 assert len(rows)==12 and all(r['errors']==0 for r in rows)
 v=[[r[k] for r in rows if r['pace']==i] for i in range(2)]
 assert len(v[0])==len(v[1])==6
 a,b=map(st.median,v)
 return dict(off=a,on=b,change_pct=round((b/a-1)*100,5),pass_medians=b<=a*threshold,pair_pass=[y<=x*threshold for x,y in zip(*v)])
long=ab('12s','p99_ms',.9)
fixed=ab('fixed','elapsed_ms',1.05)
workers=[json.loads(l) for l in (e/'d1.jsonl').read_text().splitlines()]
assert len(workers)==8 and all(r['rc']==0 and (r['worker_still_live'] is None or r['worker_still_live'] and r['worker_rc']==0) for r in workers)
assert len(get('frames'))==16
out=dict(verdict='PARTIAL',zero_keys=keys,samples_local_time_and_mtime_matches=samples,old_report_events_local=dates,raw_final_status=get('deploy-end')['status'],new_restart_confirmed=False,efi_checked=False,wake_cycles=0,shutdown_tested=False,long_ms=long,fixed_ms=fixed,shared_pair_pass=sum(a and b for a,b in zip(long['pair_pass'],fixed['pair_pass'])),cadence_runs=len(workers))
print(json.dumps(out,indent=2))
