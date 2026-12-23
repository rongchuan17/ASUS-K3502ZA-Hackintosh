from pathlib import Path
from statistics import median
import subprocess
s=Path('工具/empty.cpp').read_text().replace('#include <cstdio>','#include <cstdio>\n#include <ctime>').replace('i==tier','(tier==4 || i==tier)').replace('t<10000','t<200000').replace('assert(masks[tier]);el0=ch[tier];','for(int i=0;i<4;i++)if(masks[i])el0=ch[i];').replace('el0==ch[tier]','el0 && (tier==4 || el0==ch[tier])').replace('printf("active=', 'fprintf(stderr,"active=')
s=s[:s.index('int main')]+'''int main(){
for(int i=0;i<=4;i++){
 auto t=clock();run(true,i);
 printf("%.3f ",double(clock()-t)*1e9/CLOCKS_PER_SEC/200000);
}}
'''
p=Path('证据/bench.cpp')
p.write_text(s)
v={'rcs1':next(Path('..').glob('56-*/候选/rcs/source')),'rcs2':Path('候选/rcs/source'),'rcs3':Path('候选/rcs3/source')}
for name,src in v.items():
 subprocess.run(['clang++','-std=c++17','-O2','-I'+str(src),str(p),'-o','证据/bench-'+name],check=True)
r={k:[] for k in v}
for n in range(12):
 order=list(v)
 if n%2:order.reverse()
 for k in order:
  row=subprocess.check_output(['证据/bench-'+k],stderr=subprocess.DEVNULL,text=True)
  print(n,k,row)
  r[k].append(list(map(float,row.split())))
for k in v:print(k,'median CPU ns/dispatch',*[round(median(x),2) for x in zip(*r[k])])
