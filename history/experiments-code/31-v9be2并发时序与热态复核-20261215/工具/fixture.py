from live import *
import collections
prev=next(root.parent.glob('30-v9be2等待通知*'))
for name,path in [('v422',prev/'候选/metal-v422/source'),('v423',root/'候选/metal-v423/source')]:
 unit=scripts/('fixture-'+name);unit.mkdir(exist_ok=True)
 q=(path/'queue-candidate.m').read_text().replace('__attribute__((constructor))','')
 check('__attribute__((constructor' not in q,'constructor')
 (unit/'queue-candidate.m').write_text(q)
 binary=unit/'observe'
 sp.run(['/usr/bin/clang','-O2','-fblocks','-fno-objc-arc','-I',unit,'-I',path,'-framework','Foundation','-framework','Metal','-framework','IOSurface','-framework','CoreFoundation',*(['-DEARLY'] if name=='v423' else []),scripts/'fixture.m','-o',binary],check=True)
 p=sp.run([binary],timeout=12,capture_output=True,text=True)
 (evidence/(name+'-threads.txt')).write_text(p.stdout)
 check(p.returncode==0,(p.returncode,p.stderr))
 if name=='v423':check('matrix,384' in p.stdout,'matrix')
 for k in range(4):
  rows=[l.split(',') for l in p.stdout.splitlines() if l.startswith('return,%d,'%k)]
  ms=[float(l[3]) for l in rows]; tmo=sum(int(l[4]) for l in rows)
  print(name,k,len(ms),min(ms),stats.median(ms),max(ms),tmo,flush=True)
  released=name=='v423' and k in (0,3)
  check(len(ms)==10 and ((tmo==0 and max(ms)<15) if released else tmo==10 and min(ms)>20),'verdict')
