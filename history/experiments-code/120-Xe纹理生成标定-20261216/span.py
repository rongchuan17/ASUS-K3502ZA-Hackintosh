from pathlib import Path
s=Path('delay.py').read_text()
a=s.index('  x=[')
s=s[:a]+'''  if t<min(r[1] for r in d['trace']['intervals_us'])+50000 or t>d['trace']['snapshot_ns']/1e3-50000:continue
  windows=[]
  for eng in ('rcs','ccs','bcs'):
   for shift in (-33000,0,33000):
    windows.append(sum(max(0,min(b,t+shift+8333)-max(a,t+shift)) for a,b,k,sat in d['trace']['intervals_us'] if k==eng and not sat))
  results.append((u-t,h-g,*windows))
 for long in (False,True):
  rows=[r for r in results if (r[0]>12500)==long]
  print(n,long,len(rows),*[round(st.mean(v)) for v in list(zip(*rows))[2:]])
'''
exec(s)
