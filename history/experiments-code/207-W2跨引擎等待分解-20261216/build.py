from pathlib import Path
src=next(Path('..').glob('205-*/paced.mm')).read_text()
for k,v in [('j?128:2048','2048'),('j?16384:262144','262144'),('j?113:1807','1807'),('j?256:loops','loops'),('={256,seed+64}','={loops,seed+64}'),('parts=mode?4:1','parts=mode==2?4:1'),('if(mode==2)[cb[4] commit];','''if(mode==0)[cb[0] waitUntilCompleted];
  auto renderLaunch=now();
  [cb[4] commit];'''),('if(mode!=2)[cb[4] commit];',''),('auto end=now();','auto end=now();fprintf(stderr,"renderLaunch %d %llu\\n",i,renderLaunch);')]:
 assert k in src,k
 src=src.replace(k,v)
Path('dual.mm').write_text(src)
p=next(Path('..').glob('205-*/paced.py')).read_text().replace('./paced','./dual')
Path('dual.py').write_text(p)
