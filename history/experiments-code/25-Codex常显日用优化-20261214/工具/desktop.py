"""Read-only 3 x 10 s desktop sampling, no benchmark or display changes."""
from point import *
from stats import read,stats
from xepm import watts,rapl,conf
def status():
 return dict(t=datetime.datetime.now().astimezone().isoformat(),power=get('/usr/local/libexec/k3502za-refresh-agent','--status').decode().strip(),fan=json.loads(get('/usr/local/bin/asusfan','snapshot')),config=conf())
if __name__=='__main__':
 d=e/('desktop-'+datetime.datetime.now().strftime('%H%M%S'));d.mkdir()
 before=status()
 results=[]
 for i in range(3):
  p=d/(str(i)+'.jsonl');x=rapl();series(10,p);y=rapl()
  q=stats(read(p));q.update(power=watts(x,y),start=x,end=y)
  results.append(q)
  print(i,q['rcs'],q['bcs'],q['tcxc'],q['power'],q['idle_min'],q['changes'],flush=True)
 after=status()
 print(after['power'],after['config'],after['fan']['CurrentMode'],after['fan']['LeaseActive'],flush=True)
 (d/'summary.json').write_text(json.dumps(dict(before=before,after=after,samples=results),indent=2)+'\n')
