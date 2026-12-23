from live import *
import collections
old=next((root.parent/'07-增量诊断').glob('20261214-v9bb-审计19*/userland-v9mtlinitfix-v417/source'))
src=root/'候选/metal-v421/source'
for name,path in [('v417',old),('v421',src)]:
 d=scripts/('unit-'+name);d.mkdir(exist_ok=True)
 for file in path.glob('*.m'):
  s=file.read_text().replace('__attribute__((constructor))','')
  check('__attribute__((constructor' not in s,'ctor')
  (d/file.name).write_text(s)
 binary=d/'default'
 sp.run(['/usr/bin/clang','-O2','-fblocks','-fno-objc-arc','-I',d,'-framework','Foundation','-framework','IOSurface','-framework','Metal','-framework','CoreFoundation',scripts/'default.m','-o',binary],check=True)
 p=sp.run([binary],timeout=10,text=True,capture_output=True)
 (evidence/(name+'-default.csv')).write_text(p.stdout)
 check(p.returncode==0,(p.stderr,p.returncode))
 groups=collections.defaultdict(list)
 count=0
 for l in p.stdout.splitlines():
  k,m,a,b,c=l.split(',')
  if k=='wake':groups[int(m)].append(float(b));continue
  expect=int(a)==0 and int(b)>=3 and (name=='v417' or int(m)!=4)
  check(int(c)==expect,l)
  count+=1
 check(count==160 and len(groups)==6,'coverage')
 for mode,vals in groups.items():
  check(len(vals)==8,'runs')
  print(name,mode,round(min(vals),3),round(stats.median(vals),3),round(max(vals),3))
  if mode==5:check(min(vals)>18,'spurious wake')
  if name=='v421' and mode!=5:check(max(vals)<10,'missed wake')
 print(name,'predicates',count,'ok')
