from context import *
def agg(name):
 path=out/name/'results.csv'
 with path.open() as fp:rows=list(csv.DictReader(fp))
 mix='queues' in rows[0]
 groups={}
 for r in rows:
  check(not int(float(r['errors'])),'cb error')
  if mix:
   check(all(float(r[k])==0 for k in ['wrong','tmo','active','pending','oom']) and float(r['checked'])==float(r['handoffs'])==2*float(r['samples']),'mixed')
   key=int(float(r['queues'])),0,r['arm']
  else:
   check(all(float(r[k])==0 for k in ['split_tmo','oom','timeouts']) and float(r['cb_checked'])==float(r['handoffs'])==float(r['cb_expected']) and float(r['kernel_clean'])==1,'drawing')
   key=int(float(r['bg_queues'])),int(float(r['depth'])),r['arm']
  groups.setdefault(key,[]).append(r)
 results=[]
 cols=(['rate','p50','p99','max'] if mix else ['mean_out','commit99','bg_s','fg_s','p99_ms'])+['waits','pkg']
 for (n,depth,arm),rounds in groups.items():
  s=dict(series=name,queues=n,depth=depth,arm=arm,trials=len(rounds),checks=sum(int(float(r['checked' if mix else 'cb_checked'])) for r in rounds))
  for col in cols:s[col]=round(stats.mean(float(r[col]) for r in rounds),4)
  print(*s.values())
  results.append(s)
 table(out/name/'summary.csv',results)
if __name__=='__main__':
 for q in sys.argv[1:]:agg(q)
