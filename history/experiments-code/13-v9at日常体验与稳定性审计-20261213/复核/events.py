from datetime import datetime
import subprocess as sp,re,json
now=datetime.now().strftime('%Y-%m-%d %H:%M:%S')
pred='(process=="kernel" AND (eventMessage CONTAINS[c] "GPURestart" OR eventMessage CONTAINS[c] "timeout waiting for IntelAccelerator" OR eventMessage CONTAINS[c] "waitForStamp" OR eventMessage CONTAINS[c] "GPU Hang")) OR (process=="WindowServer" AND (eventMessage CONTAINS[c] "GPU reset" OR eventMessage CONTAINS[c] "dropped frame" OR eventMessage CONTAINS[c] "fence wait"))'
args=['/usr/bin/log','show','--start','2026-12-13 18:05:18','--end',now,'--style','compact','--info','--predicate',pred]
p=sp.run(args,capture_output=True,text=True,timeout=120,check=True)
out={'args':args,'exit':p.returncode,'errors':p.stderr[:500],'control':[],'following':[]}
for line in p.stdout.splitlines():
 if not re.match('^2026-',line):continue
 tag=re.search('GPURestart(?:Dequeued|Skipped|Begin|End)?|timeout waiting for IntelAccelerator|waitForStamp|GPU Hang|GPU reset|dropped frame|fence wait',line,re.I)
 out['control' if line[11:19]<'18:06:00' else 'following'].append([line[:23],tag[0] if tag else 'other'])
print(json.dumps(out,indent=2))
