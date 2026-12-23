from context import *
def audit(d):
 with (d/'results.csv').open() as fp:r=list(csv.DictReader(fp))
 check(len(r)==16,'trials')
 records=[]
 for depth in [8,3]:
  for arm in ['A','C']:
   group=[row for row in r if float(row['depth'])==depth and row['arm']==arm]
   check(len(group)==4,'coverage')
   for row in group:
    tag=row['tag']
    times=rows(d/(tag+'.csv'))
    check(len(times)==4800==float(row['jobs'])==float(row['handoffs']),'jobs')
    check(all(float(row[k])==0 for k in ['err','wrong','oom','active','pending','split_tmo']),'health')
    for ix,key in enumerate(['draw','compute']):
     ts=[x for x in times if x['engine']==ix]
     check(len(ts)==2400,'n')
     check(pct([x['returned']-x['enter'] for x in ts],.99)==float(row[key+'_submit99']),'submit')
     check(pct([x['completed']-x['enter'] for x in ts],.99)==float(row[key+'_lag99']),'completion')
   rec=dict(depth=depth,arm=arm,waits=sum(int(float(x['waits'])) for x in group),timeouts=sum(int(float(x['pace_tmo'])) for x in group))
   for key in ['rate','draw_out','draw_submit99','draw_lag99','compute_out','compute_submit99','compute_lag99','pkg','gt','both_ms']:
    rec[key]=round(stats.mean(float(x[key]) for x in group),3)
   records.append(rec)
   print(*rec.values())
 table(d/'summary.csv',records)
if __name__=='__main__':audit(out/'disjoint')
