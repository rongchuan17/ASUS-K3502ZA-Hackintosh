from pathlib import Path
import re
for p in sorted(Path('.').glob('[012]B-dual.log')):
 s=p.read_text()
 start=int(re.search('STAGE 191 (.+)',s)[1])
 for name in ('renderEncDesc','compEnc'):
  x=[list(map(int,l.split()[2:])) for l in s.splitlines() if l.startswith('HOOK hook_'+name+' ')]
  print(p,name,len(x),'max pre original post ms',*[round(max(t[i+1]-t[i] for t in x)/1e6,4) for i in range(3)],'original percent',round(100*sum(c-b for a,b,c,d in x)/sum(d-a for a,b,c,d in x),3),'first 150ms',sum(a-start<=150000000 for a,b,c,d in x))
