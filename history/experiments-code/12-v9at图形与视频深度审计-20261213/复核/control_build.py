from pathlib import Path
import subprocess as sp,sys
f=Path(__file__).resolve().parent
for n in ['rate','qp','size']:
 s=(f/(n+'.m')).read_text().replace('if(test==4&&i==15)change=prop(s,K(MaxKeyFrameInterval),@5);','').replace('for(int i=0;i<5;i++)','for(int i=4;i<5;i++)')
 assert 'change=prop' not in s and s.count('for(int i=4;i<5;i++)')==1
 p=f/('clean_'+n+'.m')
 p.write_text(s)
 sp.run(['clang','-O2','-fobjc-arc',p,'-o',Path(sys.argv[1])/p.stem]+sum([['-framework',m] for m in ('Foundation','VideoToolbox','CoreVideo','CoreMedia','Metal')],[]),check=True)
