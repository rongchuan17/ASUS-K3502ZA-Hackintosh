from context import *
import collections
group=sys.argv[1]
d=out/(group+'-enqueue')
statsrows=[]; by=collections.defaultdict(list)
for path in sorted(d.glob('[0-9][0-9][PC].csv')):
 tag=path.stem
 meta=load(path.with_suffix('.json'))
 version=meta['version']
 check(version==('v4.23' if tag.endswith('C') else 'v4.22'),'image')
 check(re.findall(r'v9mtlinitfix (v[0-9.]+):[^ ]+ pid=\d+\] installed hooks',path.with_suffix('.log').read_text())==[version],'log')
 r=rows(path)
 check(len(r)==24 and sum(x['tracked'] for x in r)==288 and all(not any(x[k] for k in ['err','oom','pending','active','split_tmo']) for x in r),'correctness')
 check(sum(y['pace_tmo']>0 for y in r)==meta['failures'],'timeout agreement')
 for y in r:
  check(y['enter']>0 and y['returned']>=y['enter'] and y['handler_exit']>0,'times')
  by[(version,int(y['marker']))].append(y)
for (ver,marker),part in sorted(by.items()):
 t=[y['returned']-y['enter'] for y in part]
 z=dict(version=ver,marker=marker,count=len(t),median_ms=round(stats.median(t),4),max_ms=round(max(t),4),waits=int(sum(y['waits'] for y in part)),before_release=sum(y['returned']<y['handler_exit'] for y in part),before_trigger=sum(y['returned']<y['trigger'] for y in part),timeouts=int(sum(y['pace_tmo'] for y in part)))
 print(*z.values())
 statsrows.append(z)
if statsrows:table(d/'summary.csv',statsrows)
