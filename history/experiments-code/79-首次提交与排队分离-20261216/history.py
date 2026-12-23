from pathlib import Path
import re,hashlib
seen=set()
for f in sorted(Path('history.lst').read_text().splitlines()):
 data=Path(f).read_bytes()
 digest=hashlib.sha256(data).hexdigest()
 if digest in seen:continue
 seen.add(digest)
 text=data.decode(errors='replace')
 rows=re.findall(r'^\[\s*(\d+\.\d+)\]: .*?XeNG V509 (init|withOptions) lrca=(\w+) (.+)$',text,re.M)
 last={};span=[]
 for tm,kind,addr,tail in rows:
  if kind=='init':last[addr]=float(tm)
  elif addr in last:span.append(round(1000*(float(tm)-last.pop(addr)),4))
 print(Path(f).name,len(rows),min([float(t[0])for t in rows],default=None),max([float(t[0])for t in rows],default=None),'V508 dumps',text.count('V508: slot pg1'),'paired',len(span),'ms',sorted(span)[:2],sorted(span)[-2:],digest[:9])
