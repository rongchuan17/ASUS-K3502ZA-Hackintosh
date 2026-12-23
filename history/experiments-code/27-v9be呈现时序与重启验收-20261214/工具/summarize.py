from lib import *
def main():
 shots=[w/'start.json',w/'before-cadence.json',w/'after-cadence.json',w/'final.json',j/'matched/start.json',j/'matched/final.json',j/'scaling-start.json',j/'scaling-end.json',j/'traces/start.json',j/'traces/final.json',j/'afterloads.json',j/'end.json']
 obs=[]
 for p in shots:
  rec=load(p);x=rec['runtime_details']
  check(x['boot_session']==boot and x['loaded_uuid'].upper()==post.uid and x['build_tag']==post.tag and rec['install_details']==load(e/'start.json')['install_details'],'driver')
  check(x['runtime_status']=='PASS' and not x['reports']['dedup_current_boot'] and not x['reports']['unverified'] and all(v==0 for v in x['zero_counters'].values()) and len(x['zero_counters'])==10,'health')
  obs.append(dict(when=rec['read_at'],source=str(p.relative_to(o.parent)),**rec['queues'],**x['zero_counters']))
 table(j/'sessions.csv',obs)
 rows1=[]
 for arm,path in [('bc',e/'bc-daily'),('be2-start',w/'daily'),('be2-end',j/'settled')]:
  z=load(path/'summary.json');p=readmeter.report(readmeter.read(path/'meter.jsonl'))
  check(all(z[k]==v for k,v in p.items()),'sensor recheck')
  rows1.append(dict(arm=arm,chat=z['front'].get('chat',0),width=min(i.get('width',0) for i in z['window']),temp=z['temp'][1],**{k:z[k] for k in ('idle_min','rcs','bcs','ia','gt','pkg','health','codex','ws')}))
 table(j/'desktop.csv',rows1)
 for p in ['traces/hashes.json','matched/be2-other/hashes.json']:
  for file,digest in load(j/p).items():check(sha(Path(file))==digest,'version drift')
 frames=list(csv.DictReader((j/'matched/result.csv').open()))
 check(len(frames)==8 and all(int(x['chat'])==int(x['unknown'])==0 and int(x['width'])==697 and int(x['height'])==702 for x in frames),'matching')
 for d in ['traces','matched']:
  x,y=[load(j/d/(x+'.json'))['queues'] for x in ['start','final']]
  print(d,{k:y[k]-x[k] for k in x})
 print('runtime snapshots',len(obs),'boot',boot)
 print('latest',obs[-1])
if __name__=='__main__':main()
