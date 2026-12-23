from evidence import *
import tempfile,subprocess as sp
with tempfile.TemporaryDirectory(dir=w) as tmp:
 exe=Path(tmp)/'cost'
 sp.run(['/usr/bin/clang++','-std=c++17','-O2','-I',src/'source',t/'cost.cpp','-o',exe],check=True)
 with (a/'cost.csv').open('w') as o:sp.run([exe],stdout=o,check=True)
rows=list(csv.DictReader((a/'cost.csv').open()))
check(len(rows)==96,'size')
def batch(v):
 return [stat.mean(float(x['ns'])for x in rows if x['variant']==v and int(x['block'])==i) for i in range(24)]
o=batch('v9be2');n=batch('Cross41');d=[y-x for x,y in zip(o,n)]
s=dict(n=24,old_ns=stat.median(o),new_ns=stat.median(n),paired_ns=stat.median(d),higher=sum(x>0 for x in d));dump('cost.json',s);print(s)
