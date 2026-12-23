from run import *
from refine import new
h.versions=versions={'417':current,'426':base,'428':new}
compile_case=h.compile_case
import csv,statistics as st,itertools
def table(p,rows):
 with (a/p).open('w') as f:
  out=csv.DictWriter(f,fieldnames=list(rows[0]));out.writeheader();out.writerows(rows)
focus='focus' in sys.argv
prefix='focus-' if focus else ''
def test():
 with tempfile.TemporaryDirectory(dir=r) as tmp:
  d=Path(tmp);(d/'speed.m').write_text((prev/'工具/speed.m').read_text().replace('#include "lifecycle.m"',(prev/'工具/lifecycle.m').read_text()))
  p=d/'speed.m'
  p.write_text(p.read_text().replace('mark(b,R,0,0,0);','b->state=MTLCommandBufferStatusNotEnqueued;mark(b,R,0,0,0);'))
  if focus:
   p=d/"speed.m";p.write_text(p.read_text().replace("#define N 8192","#define N 32768"))
  exes={v:compile_case(d,v,d/'speed.m') for v in versions}
  ps={v:sp.Popen([exe],stdin=sp.PIPE,stdout=sp.PIPE,text=True) for v,exe in exes.items()}
  def bench(v,n,i,j):
   p=ps[v]
   print(n,file=p.stdin,flush=True)
   line=p.stdout.readline().strip().split(',')
   check(line[:3]==[v,str(n),('32768' if focus else '8192')] and len(line)==7,'speed')
   return dict(version=v,threads=n,pair=i,order=j,count=int(line[2]),wall_ns=float(line[3]),cpu_ns=float(line[4]),p50_ns=int(line[5]),p99_ns=int(line[6]))
  out=[]
  try:
   for v in ps:bench(v,2,-1,0)
   for i,order in enumerate(list(itertools.permutations(versions))*(4 if focus else 2)):
    seq=(1,2) if focus else (1,2,4,8)
    for n in seq[i%len(seq):]+seq[:i%len(seq)]:
     for j,v in enumerate(order):out.append(bench(v,n,i,j))
  finally:
   for p in ps.values():p.stdin.close()
   for p in ps.values():check(p.wait(timeout=5)==0,'process')
  table((prefix+'timings.csv'),out)
def summarize():
 rows=list(csv.DictReader((a/(prefix+'timings.csv')).open()))
 check(len(rows)==144,'count')
 result=[]
 for n in (['1','2'] if focus else ['1','2','4','8']):
  for v in versions:
   sel=[z for z in rows if z['threads']==n and z['version']==v]
   check(len(sel)==(24 if focus else 12) and len(set(z['pair'] for z in sel))==(24 if focus else 12),'pairs')
   ref=sorted([z for z in rows if z['threads']==n and z['version']==list(versions)[-1]],key=lambda x:int(x['pair']))
   d=dict(threads=n,version=v)
   for metric in ['wall_ns','cpu_ns','p50_ns','p99_ns']:
    vals=[float(z[metric]) for z in sel]
    delta=[100*(float(ref[int(x['pair'])][metric])/float(x[metric])-1) for x in sel]
    d[metric]=round(st.median(vals),2);d[metric+'_delta_pct']=round(st.median(delta),2);d[metric+'_wins']=sum(e<0 for e in delta)
   result.append(d)
   print(n,v,*[d[k] for k in ('wall_ns','cpu_ns','p99_ns','wall_ns_delta_pct','cpu_ns_delta_pct','p99_ns_delta_pct','cpu_ns_wins','p99_ns_wins')])
 table(prefix+'speed.csv',result)
if __name__=='__main__':
 if 'report' not in sys.argv:test()
 summarize()
