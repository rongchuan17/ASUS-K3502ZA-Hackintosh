from frames import *
def audit(path):
 tag=path.stem
 p=path.parent
 z=load(path)
 x=z['metrics']; raw=p/(tag+'.csv')
 check(sha(raw)==x['csv_sha256'] and x['csv']==raw.name,'csv')
 dt=detail(raw)
 check(x['cb_errs']==0 and all(v['before']==v['after']==0 for v in x['kernel_health_deltas'].values()),'health')
 check(z['start']['boot']==z['end']['boot']==boot and z['start']['mode']==z['end']['mode']==standard,'boot')
 check(dt['version']==('v4.23' if tag.endswith('C') else 'v4.17'),'driver')
 check(dt['complete_receipt'] and abs(dt['p99']-x['host_lag_p99_ms'])<.003 and abs(dt['p50']-x['host_lag_p50_ms'])<.003,'percentiles')
 ok=lambda t:x['probe_wall_start']<=t<=x['probe_wall_end']
 samples=[a for a in readmeter.read(p/(tag+'.jsonl')) if ok(a['wall'])]
 meter=readmeter.report(samples)
 check(meter==z['measurement'] and meter['health'] and meter['sched']['rcs_el1_seen']==0,'meter')
 focus=[s.split()[1] for s in (p/(tag+'.focus')).read_text().splitlines() if ok(float(s.split()[0]))]
 check(focus==z['focus'] and len(focus)>=28,'focus')
 sizes=sorted(set((a.get('width',0),a.get('height',0)) for a in meter['window']))
 work=0;strict=True;first_margin=None;last_margin=None;frame_margin=None
 if x['load']=='heavy':
  wp=p/(tag+'.worker.csv')
  check(sha(wp)==x['worker_csv_sha256'] and x['worker_errors']==0 and x['worker_full_coverage'],'worker')
  wk=rows(wp)
  check(len(wk)==x['worker_batches'] and all(y['status']==4 for y in wk),'status')
  first_margin=round((x['probe_wall_start']-wk[0]['submit_wall_s'])*1000,4)
  last_margin=round((max(y['done_wall_s'] for y in wk)-x['probe_wall_end'])*1000,4)
  strict=wk[0]['submit_wall_s']<=x['probe_wall_start'] and max(y['done_wall_s'] for y in wk)>=x['probe_wall_end']
  frames=rows(raw)
  frame_margin=round((min(z['host_t'] for z in frames)-wk[0]['submit_mach_s'])*1000,4)
  check(frame_margin>=0 and max(y['done_mach_s'] for y in wk)>=max(z['presented_t'] for z in frames),'frame coverage')
  work=round(sum(ok(y['done_wall_s']) for y in wk)/(x['probe_wall_end']-x['probe_wall_start']),2)
 valid=dt['nonpos']==0 and len(samples)>=29 and len(meter['window'])>=5 and all(a>200 and b>200 for a,b in sizes) and meter['temp'][2]<97
 passed=valid and min(dt['he'],dt['hv'])>=95 and dt['p50']<=32 and dt['p99']<=45
 check(passed==z['passed'] and valid==z['valid'],'verdict mismatch')
 dt.update(strict=strict,first_margin=first_margin,last_margin=last_margin,frame_margin=frame_margin)
 valid=valid and strict
 passed=passed and strict
 dt.update(load=x['load'],passed=passed,valid=valid,work_s=work,queue99=x['pregpu_p99_ms'],rcs=meter['rcs'],ccs=meter['ccs'],pkg=meter['pkg'],gt=meter['gt'],ia=meter['ia'],peak=meter['temp'][2],chat=focus.count('chat'),other=focus.count('other'),window=sizes)
 return dt
def main():
 d=out/'reference'
 for path,digest in load(d/'hashes.json').items():check(sha(Path(path))==digest,'changed tool')
 results=[audit(p) for p in sorted(d.glob('[1-8][AC].json'))]
 for r in results:print(*[r[k] for k in ['tag','he','p50','p99','bad','early_both','work_s','chat','window','passed']])
 if len(results)==8 and (d/'final.json').is_file():
  check([r['tag'] for r in results]==[str(i+1)+k for i,k in enumerate('ACCAACCA')],'order')
  for label in ['initial','final']:
   v=load(d/(label+'.json'))
   check(v['runtime_status']==v['install_status']=='PASS' and v['runtime_details']['boot_session']==boot and not any(v['runtime_details']['zero_counters'].values()),'runtime')
  table(d/'audit.csv',results)
  aggregate=[]
  for ver in ['v4.17','v4.23']:
   for kind in ['quiet','heavy']:
    part=[r for r in results if r['version']==ver and r['load']==kind]
    check(len(part)==(3 if kind=='heavy' else 1),'count')
    s=dict(version=ver,load=kind,rounds=len(part),passed=sum(r['passed'] for r in part),invalid=sum(not r['valid'] for r in part))
    s.update({k:round(stats.mean(r[k] for r in part),3) for k in ['he','hv','p50','p99','queue99','work_s','pkg','gt','ia','rcs','ccs','lead']})
    s.update({k:sum(r[k] for r in part) for k in ['nonpos','bad','early_both','late','early_late','inverted']})
    aggregate.append(s)
  table(d/'summary.csv',aggregate)
 else:print('incomplete',len(results))
if __name__=='__main__':main()
