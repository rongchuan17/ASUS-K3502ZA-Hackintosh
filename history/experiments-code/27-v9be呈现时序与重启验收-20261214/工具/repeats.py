from lib import *
base=next(o.parent.glob('25-Codex常显*/证据/sidepilot'))
def main():
 out=[]
 for title,d in [('bc-previous',base),('bc-other',e/'bc-wide'),('be2-chat',w/'be2-native'),('be2-other',j/'matched/be2-other')]:
  for p in sorted(d.glob('native-*.csv')):
   if '.worker.' in p.name:continue
   q=load(p.with_suffix('.json'));check(q['csv_sha256']==sha(p),'hash')
   visible=[x for x in rows(p) if x['presented_t']>0]
   found=0
   for i,(x,y) in enumerate(zip(visible,visible[1:])):
    if x['presented_t']<y['presented_t']:continue
    found+=1
    for z in visible[max(0,i-1):i+3]:
     out.append(dict(group=title,tag=p.stem,**{k:z[k] for k in ['tick_seq','host_t','commit_t','gpu_start_t','gpu_end_t','pre_gpu_ms','final_present_at_t','presented_t','present_dt_ms','host_to_present_ms']}))
   check(found==q['non_pos_intervals'],'nonpositive count')
 table(j/'repeats.csv',out)
 print('old pilot, boot',load(base/'native-heavy-r1.conditions.json')['start']['boot'])
 print('same as v9bc baseline',load(base/'native-heavy-r1.conditions.json')['start']['boot']==load(e/'start.json')['runtime_details']['boot_session'])
 for case in out:
  if case['present_dt_ms']<=0:print(case)
if __name__=='__main__':main()
