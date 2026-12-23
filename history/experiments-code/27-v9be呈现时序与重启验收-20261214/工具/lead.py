"""Assess how sensitivity to requested presentation lead affects comparison. Never drop failing rounds."""
from lib import *
def analyze(label,p):
 x=rows(p)
 a=[i for i in x if i['presented_t']>0]
 def dif(x,y):return (x-y)*1000
 med=lambda sel:round(stats.median(map(sel,a)),3)
 lead=lambda v:dif(v['final_present_at_t'],v['host_t'])
 gpu=lambda v:dif(v['final_present_at_t'],v['gpu_end_t'])
 post=lambda v:dif(v['presented_t'],max(v['final_present_at_t'],v['gpu_end_t']))
 t=med(lead); counts=[]
 for low,high in [(-999,16.667),(16.667,999)]:
  group=[(i,k) for i,k in zip(a,a[1:]) if low<=lead(i)<high and low<=lead(k)<high]
  hit=sum(abs(dif(k['presented_t'],i['presented_t'])-1000/60)<=2.2 for i,k in group)
  counts.extend([len(group),hit])
 return dict(arm=label,tag=p.stem,observed=len(a),lead50=t,leadGPU50=med(gpu),tickToTarget50=med(lambda v:dif(v['target_t'],v['host_t'])),post50=med(post),submitP50=med(lambda v:dif(v['commit_t'],v['host_t'])),preP50=med(lambda v:v['pre_gpu_ms']),earlyCount=sum(gpu(v)>=1000/120 for v in a),host45=sum(dif(v['presented_t'],v['host_t'])>45 for v in a),shortPairs=counts[0],shortHits=counts[1],longPairs=counts[2],longHits=counts[3],skipped=sum(v['skipped_slots'] for v in a),nonpositive=sum(q['presented_t']<=p['presented_t'] for p,q in zip(a,a[1:])))
def main():
 records=[]
 for label,d in [('bc-other',e/'bc-wide'),('be2-chat',w/'be2-native'),('be2-other',j/'matched/be2-other')]:
  if not (d/'series.json').exists():continue
  for r in load(d/'series.json'):records.append(analyze(label,d/(r['tag']+'.csv')))
 for d in sorted((j/'traces').glob('*/frames.csv')):records.append(analyze('trace-'+d.parent.name,d))
 table(j/'lead.csv',records)
 for r in records:print(*(r[k] for k in ('arm','tag','lead50','leadGPU50','post50','host45','shortPairs','shortHits','longPairs','longHits')))
if __name__=='__main__':main()
