from audit import *
def stat(d):
 rs=[]
 for j in sorted(d.glob('*.conditions.json'),key=lambda f:load(f)['start']['time']):
  b=j.name.split('.')[0];audit(d,b)
  fr=[x for x in rows(d/(b+'.csv')) if x['presented_t']>0]
  late=[x for x in fr if x['presented_t']-x['host_t']>.045]
  pairs=list(zip(fr,fr[1:]))
  bad=[(x,y) for x,y in pairs if abs((y['presented_t']-x['presented_t'])*1000-1000/60)>2.2]
  def early(x):return x['gpu_end_t']<=x['final_present_at_t']-1/120
  def ongrid(x,y):return abs((y['final_present_at_t']-x['final_present_at_t'])*1000-1000/60)<=2.2
  m=load(j)['measurement'];k=m['sched']
  rs.append(dict(tag=b,shown=len(fr),lag45=len(late),early45=sum(map(early,late)),ready45=sum(x['gpu_end_t']<=x['final_present_at_t'] for x in late),
   bad=len(bad),scheduled=sum(ongrid(x,y) for x,y in bad),both_early=sum(ongrid(x,y) and early(x) and early(y) for x,y in bad),
   gpu99=pct([(x['gpu_end_t']-x['gpu_start_t'])*1000 for x in fr],.99),drawable99=pct([x['drawable_wait_ms'] for x in fr],.99),
   ccs=m['ccs'],bcs=m['bcs'],rcs=m['rcs'],hw=k['async_hw_waits'],defers=k['async_defers'],single=k['rcs-single-el-blocks'],el1=k['rcs_el1_seen']))
 return rs
if __name__=='__main__':
 for d in sorted(p.parent for p in e.glob('*/hashes.json')):
  table=stat(d)
  if table:
   with (d/'latency.csv').open('w') as out:
    w=csv.DictWriter(out,fieldnames=table[0]);w.writeheader();w.writerows(table)
   print((d/'latency.csv').read_text())
