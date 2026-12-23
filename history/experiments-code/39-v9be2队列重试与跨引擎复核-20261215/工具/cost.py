from rotate import *
import statistics as st,csv,tempfile
def test():
 source=(t/'wait.cpp').read_text().split('int main(){')[0]+(t/'retrycost.cpp').read_text()
 with tempfile.TemporaryDirectory(dir=r) as tmp:
  d=Path(tmp);(d/'test.cpp').write_text(source)
  sp.run(['/usr/bin/clang++','-O2','-std=c++17','-I',a,'-I',rot/'source',d/'test.cpp','-o',d/'test'],check=True)
  (a/'cost.csv').write_text(sp.check_output([d/'test'],text=True,timeout=80))
def summarize(bounded=False):
 rows=list(csv.DictReader((a/'cost.csv').read_text().splitlines()))
 check(len(rows)==864,'trials')
 summary=[]
 for n,m in sorted({(int(z['bound']),int(z['mode'])) for z in rows}):
  g=[z for z in rows if int(z['bound'])==n and int(z['mode'])==m]
  def pattern(v):
   vals=set((int(z['calls']),int(z['filled'])) for z in g if int(z['variant'])==v)
   check(len(vals)==1,'deterministic')
   return vals.pop()
  b=pattern(0);c=pattern(1)
  check(b==[(n,0),(1,1),(n,0),(n,0),(n,0)][m] and c==[(n,0),(1,1),(n+1 if bounded else 64,0),(n+1,1),(2,1)][m],'coverage')
  orig=[];new=[]
  for i in range(12):
   vals=[z for z in g if int(z['block'])==i]
   check(''.join(z['variant'] for z in vals) in ('0110','1001'),'pairs')
   for v,arr in enumerate((orig,new)):arr.append(st.mean(float(z['ns']) for z in vals if int(z['variant'])==v))
  summary.append([n,m,*b,*c,round(st.median(orig),2),round(st.median(new),2),round(st.median([100*(y/x-1) for x,y in zip(orig,new)]),2)])
 with (a/'cost-summary.csv').open('w') as f:
  w=csv.writer(f);w.writerow(['bound','mode','old_calls','old_selected','new_calls','new_selected','old_ns','new_ns','paired_pct']);w.writerows(summary)
if __name__=='__main__':test();summarize()
