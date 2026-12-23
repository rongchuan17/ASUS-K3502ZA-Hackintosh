from pair import *
import statistics,csv,tempfile
def code(path,name):
 s=(path/'source/kern_gen11.cpp').read_text()
 i=s.index('static void asusWakeSourceEvent(' if name=='old' else 'static inline void asusWakeCsbPair(')
 return s[i:s.index('\n}',i)+2]+'\n'
def summarize():
 raw=list(csv.DictReader((a/'timing.csv').read_text().splitlines()))
 check(len(raw)==256,'size')
 results=[]
 for m in range(4):
  seq=[]
  for i in range(16):
   chunk=[z for z in raw if int(z['mode'])==m and int(z['pass'])==i]
   check([int(z['version']) for z in chunk]==[i%2,1-i%2,1-i%2,i%2] and [int(z['order']) for z in chunk]==list(range(4)),'order')
   def avg(v):return statistics.mean(int(z['cpu_ns'])/int(z['n']) for z in chunk if int(z['version'])==v)
   x,y=avg(0),avg(1)
   seq.append((x,y,(y/x-1)*100))
  out=[round(statistics.median(v),3) for v in zip(*seq)]
  results.append([m,*out,sum(z[2]<0 for z in seq)])
 with (a/'pair-summary.csv').open('w') as f:
  w=csv.writer(f);w.writerow(['mode','old_ns','new_ns','delta_pct','wins']);w.writerows(results)
 print(results)
if __name__=='__main__':
 for path,name in [(ref,'old'),(pair,'new')]:
  (a/(name+'pair.inc')).write_text(code(path,name))
 with tempfile.TemporaryDirectory(dir=root) as tmp:
  exe=Path(tmp)/'host'
  for name,opts in [('pair-fast.log',['-O2']),('pair-checked.log',['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all']),('timing.csv',['-O2','-DBENCH'])]:
   sp.run(['/usr/bin/clang++','-std=c++17','-I',ref/'source','-I',a,*opts,t/'pairs.cpp','-o',exe],check=True)
   result=sp.check_output([exe],text=True,timeout=45);(a/name).write_text(result)
   if name.endswith('.log'):print(result,flush=True)
 summarize()
