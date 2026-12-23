from lib import *
import latency
def status(name):
 s=load(w/(name+'.json'));r=s['runtime_details']
 check(r['boot_session']==boot and r['loaded_uuid'].upper()==post.uid and r['build_tag']==post.tag,'wrong loaded driver')
 check(s['install_details']==load(e/'start.json')['install_details'] and r['runtime_status']==s['install_status']=='PASS','health')
 check(len(r['zero_counters'])==10 and all(x==0 for x in r['zero_counters'].values()),'health counters')
 check(s['ioreg']['xe-wa-boot-fw-ack-mask']==15,'boot ack')
 s.update(sleep_status=r['sleep_status'],shutdown_status=r['shutdown_status'])
 return s
def series(root,group,version):
 d=root/group;audit.e=root;latency.e=root
 for p,val in load(d/'hashes.json').items():check(sha(Path(p))==val,p)
 rs=load(d/'series.json');check(len(rs)==4,'round count')
 stage={x['tag']:x for x in latency.stat(d)}
 values=[]
 for idx,r in enumerate(rs):
  tag=r['tag'];q=load(d/(tag+'.json'))
  check(r==load(d/(tag+'.conditions.json')),'round mismatch')
  check((idx!=0)==(q['load']=='heavy'),'load')
  x=audit.audit(d,tag);check(x['passed']==r['passed'],'score mismatch')
  x['valid']=r['valid'];x.update(stage[tag]);x.update(version=version,ia=r['measurement']['ia'],idle=r['measurement']['idle_min'])
  a=[l.split()[1] for l in (root/(group+'-focus.log')).read_text().splitlines() if q['probe_wall_start']<=float(l.split()[0])<=q['probe_wall_end']]
  check(len(a)>=28 and x['el1']==0 and x['codex'] and x['peak']<97,'sampling')
  x.update(chat=a.count('chat'),other=a.count('other'),unknown=a.count('unknown'),hw_block=r['measurement']['sched']['bcs_idlw'])
  values.append(x)
 return values
def main():
 data=[status(x) for x in ['start','before-cadence','after-cadence','final']]
 a,b,c,end=data
 check(boot!=load(e/'start.json')['runtime_details']['boot_session'],'boot unchanged')
 check(load(e/'bc-wide/hashes.json')==load(w/'be2-native/hashes.json'),'probe/worker versions')
 x=series(e,'bc-wide','bc');y=series(w,'be2-native','be2');table(j/'comparison.csv',x+y)
 print('foreground',[(r['chat'],r['other'],r['width']) for r in x+y])
 fields=['hv','he','lag50','lag99','pre99','resid99','gpu99','drawable99','pkg','ia','gt','rcs','ccs','bcs','batches','peak']
 rows1=[]
 for k in fields:
  av,bv=[stats.mean(r[k] for r in group[1:]) for group in (x,y)]
  rows1.append(dict(metric=k,bc=round(av,3),be2=round(bv,3),delta=round(bv-av,3)))
 table(j/'heavy-mean.csv',rows1)
 deltas=[]
 for name,p,q in zip(['function','cadence','after_cadence'],data,data[1:]):
  vals={k:q['queues'][k]-p['queues'][k] for k in p['queues']}
  check(min(vals.values())>=0,'counters')
  deltas.append(dict(stage=name,**vals))
 table(j/'queue-deltas.csv',deltas)
 native=load(w/'functional.json');extra=load(w/'extra.json')
 check(len(native['results'])==native['passed']==19 and all(r['ok'] and r['rc']==0 for r in native['results']),'functional')
 check(extra['all_passed'] and extra['p104_gen_workload_v3']['metrics']['cb_exact']==1,'extra')
 rounds=[load(w/'be2-native'/(row['tag']+'.json')) for row in y]
 receipt=dict(schema='v9be2-post-reboot',boot_session=boot,pre_reboot_boot_session=load(e/'start.json')['runtime_details']['boot_session'],before_verify=a,after_verify=end,ioreg_v9bc_before=a['ioreg'],ioreg_v9bc_after=end['ioreg'],part_a_native_regression=native,part_a_extra_v9bc=extra,part_b_native_cadence={'rounds':rounds},compatibility='Original v9bc gate field names retained. Kernel identity determined by loaded UUID and build tag.')
 report=v.gate.evaluate_receipt(receipt,allow_same_boot=False)
 for name,obj in [('post-reboot-verify',receipt),('strict',report)]:
  (j/(name+'.json')).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
 print({k:a for k,a in report.items() if k.endswith('_verdict') or k=='overall_passed'})
 if not (j/"parallel/results.json").exists():return
 sched=[]
 for n,d in [(1,1),(1,4),(2,2),(4,1),(4,4)]:
  for variant,folder in [('bc',e/'bc-parallel'),('be2',j/'parallel')]:
   subset=[x for x in load(folder/'results.json') if x['bg_queues']==n and x['depth']==d]
   check(len(subset)==2 and all(x['bg_draws']==1440 and x['kernel_clean']==x['cb_exact']==x['counters_valid']==x['boot_matched']==1 and x['errors']==0 for x in subset),'scaling')
   sched.append(dict(kernel=variant,q=n,depth=d,**{k:round(stats.mean(x[k] for x in subset),3) for k in ['bg_s','fg_s','p50_ms','p99_ms','pkg']}))
 table(j/'scaling.csv',sched)
if __name__=='__main__':main()
