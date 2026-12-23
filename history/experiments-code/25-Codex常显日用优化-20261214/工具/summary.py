from audit import *
from readmeter import report
from collections import Counter
def compare_group(d):
 out=[]
 hist=load(d/'series.json')
 shape=[s['tag'] for s in hist]
 for z in hist:
  tag=z['tag'];q=load(d/(tag+'.json'))
  rec=audit(d,tag)
  check(rec['passed']==z['passed'],'verdict mismatch')
  focus=e/(d.name+'-focus.log')
  if focus.is_file():
   times=[(float(s),app) for s,app in (r.split() for r in focus.read_text().splitlines()) if q['probe_wall_start']<=float(s)<=q['probe_wall_end']]
   rec['front']=dict(Counter(app for _,app in times))
   rec['focus_continuous']=len(times)>=29 and all(y[0]-x[0]<1.5 for x,y in zip(times,times[1:]))
  else:rec['front']=None
  raw=read(d/(tag+'.jsonl'))
  rec['credits']=sorted(set(i['high_pri_credits'] for i in raw))
  rec['scheduled_conflict']=z['measurement']['sched']
  out.append(rec)
 return dict(name=d.name,rounds=out,full=shape==['native-quiet-r1','native-heavy-r1','native-heavy-r2','native-heavy-r3'],all_rounds_pass=all(r['passed'] for r in out) and len(out)>0)
def build():
 initial,final=[load(e/(n+'.json')) for n in ['start','final']]
 check(initial['read_at']<final['read_at'] and initial['runtime_details']['boot_session']==final['runtime_details']['boot_session'],'runtime boot')
 check(all(s['install_status']==s['runtime_status']=='PASS' for s in [initial,final]),'runtime error')
 groups=[compare_group(p.parent) for p in sorted(e.glob('*/series.json'))]
 for g in groups:
  print(g['name'],g['full'],g['all_rounds_pass'],[(s['he'],s['lag99'],s['front'],s['credits']) for s in g['rounds']])
 summary={'start':initial['read_at'],'end':final['read_at'],'boot_session':final['runtime_details']['boot_session'],'current_lib':final['install_details']['libv9mtlinitfix.dylib'],'runtime_zero':final['runtime_details']['zero_counters'],'cadence':groups,'desktop':list(csv.DictReader((e/'desktop.csv').open())),'focus_samples':{p.stem:report(read(p)) for p in sorted(e.glob('sidepilot-*.jsonl'))},'unchanged_default_tuning':False,'unverified':['shutdown since rollback','sleep since rollback']}
 if (e/'credits32-restore.json').is_file():
  data=load(e/'credits32-restore.json')
  summary['unchanged_default_tuning']=data['rc']==0 and data['before']['mode']==data['after']['mode'] and data['after']['mode']['high_pri_credits']==16
 summary['passing_full_groups']=[g['name'] for g in groups if g['full'] and g['all_rounds_pass']]
 (e.parent/'verification.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n')
if __name__=='__main__':build()
