"""Profile only app graphics helpers. Persist function-level statistics, no paths or process memory."""
import json,re,subprocess as sp,collections,tempfile
from pathlib import Path
e=Path(__file__).resolve().parents[1]/'证据'
def one(pid,expected):
 info=sp.check_output(['/bin/ps','-p',str(pid),'-o','ppid=,pcpu=,comm='],text=True).strip().split(None,2)
 if info[0]!='476' or Path(info[-1]).name!=expected:raise RuntimeError('changed pid')
 with tempfile.TemporaryDirectory() as tmp:
  path=Path(tmp)/'profile.txt'
  p=sp.run(['/usr/bin/sample',str(pid),'5','10','-file',str(path)],capture_output=True,text=True,timeout=35)
  if p.returncode or not path.exists():
   print(pid,p.returncode,re.sub(r'/\S+','[path]',p.stderr+p.stdout)[:450],flush=True)
   return
  text=path.read_text(errors='replace')
 tree=text.split('Call graph:')[-1].split('Total number in stack')[0].split('Sort by top')[0].split('Binary Images:')[0]
 totals=collections.Counter();tops=collections.Counter();threads=[];lines=[]
 rx=re.compile(r'^([ |!:+.]+)(\d+)\s+(.+?)\s+\(in ([^)]*)\)')
 for ln in tree.splitlines():
  if 'Thread_' in ln:threads.append(re.sub('0x[0-9a-f]+','',ln.strip())[:100])
  m=rx.match(ln)
  if not m:continue
  indent,n,fn,img=m.groups()
  fn=re.sub(r'0x[\da-f]+','addr',fn)[:120];img=Path(img).name[:72]
  lines.append((len(indent),int(n),fn,img))
  totals[(fn,img)]=max(totals[(fn,img)],int(n))
 for i,(dep,n,fn,img) in enumerate(lines):
  if i+1==len(lines) or lines[i+1][0]<=dep:tops[fn+' @ '+img]+=n
 interesting=[(n,k,img) for (k,img),n in totals.most_common() if re.search('v9mtl|xedrv|v9hdr|intel|blit|waitUntil|Drawable|Metal|IOSurface|CoreAnimation|composi|raster|swiftshader|skia|quartzcore|gpu|angle|IOConnect',k+' '+img,re.I)]
 z=dict(pid=pid,cpu_before=info[1],duration=5,interval_ms=10,threads=threads[:60],lines=len(lines),leaf=tops.most_common(90),interesting=interesting[:130],hot=[(n,k,img) for (k,img),n in totals.most_common(75)])
 (e/('profile-%d.json'%pid)).write_text(json.dumps(z,indent=1)+'\n')
 print(pid,len(lines),tops.most_common(5),interesting[:4],flush=True)
for pid,name in [(732,'Codex (Aperitif)'),(811,'Codex (Aperitif Renderer)')]:one(pid,name)
