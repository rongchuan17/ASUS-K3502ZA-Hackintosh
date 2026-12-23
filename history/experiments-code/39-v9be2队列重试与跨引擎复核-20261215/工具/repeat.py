from rotate import *
import csv,statistics as st,tempfile
data=a/'repeat.csv'
def run():
 raw=(prev/'工具/rcs.cpp').read_text()
 raw=sub(raw,'../候选/kernel-sched/source/ASUSRcsPriSched.hpp',str(rot/'source/ASUSRcsPriSched.hpp'))
 raw=sub(raw,'(ARGS,&m.n);','(ARGS,&m.n,&m.wait);')
 raw=sub(raw,'const int count=50000;', 'const int count=24576;')
 raw=raw[:raw.index('int main(')]+'''
int main(){
 verify();
 puts("sparse,bound,one_ready,block,order,ns_per_call");
 std::mt19937_64 gen(39002);
 for(int j=0;j<16;j++){
   int seq[28];for(int i=0;i<28;i++)seq[i]=i;
   std::shuffle(seq,seq+28,gen);
   for(int sel:seq){
     int nums[]={1,2,4,8,16,24,32};
     int n=nums[sel%7],active=(sel/7)%2,sparse=sel/14;
     for(int k=0;k<4;k++){
       bool b=((j+sel)%2)^(k==1||k==2);
       double ns=b?bench<true>(n,active,sparse):bench<false>(n,active,sparse);
       printf("%d,%d,%d,%d,%c,%.5f\\n",sparse,n,active,j,b?'B':'A',ns);
     }
   }
 }
}
'''
 (a/'repeat.cpp').write_text(raw)
 with tempfile.TemporaryDirectory(dir=r) as tmp:
  exe=Path(tmp)/'bench'
  sp.run(['/usr/bin/clang++','-std=c++17','-O2','-I',ref/'source',a/'repeat.cpp','-o',exe],check=True)
  v=sp.check_output([exe],text=True,timeout=120)
  check(v.splitlines()[0]==(out/'rcs-fast.log').read_text().strip(),'self test')
  data.write_text(v.split('\n',1)[1])
def summary():
 rows=list(csv.DictReader(data.read_text().splitlines()))
 check(len(rows)==1792,'length')
 cases={}
 for z in rows:
  key=(int(z['sparse']),int(z['bound']),int(z['one_ready']))
  cases.setdefault(key,{}).setdefault(int(z['block']),[]).append((z['order'],float(z['ns_per_call'])))
 output=[]
 check(len(cases)==28,'cases')
 for key,groups in sorted(cases.items()):
  check(sorted(groups)==list(range(16)),'n')
  d=[];x=[];y=[]
  for j,v in groups.items():
   check(''.join(p[0] for p in v) in ('ABBA','BAAB'),'order')
   one,two=[st.mean(num for name,num in v if name==s) for s in ('A','B')]
   x.append(one);y.append(two);d.append(100*(two/one-1))
  output.append([*key,round(st.median(x),3),round(st.median(y),3),round(st.median(d),2),sum(z<0 for z in d)])
 with (a/'repeat-summary.csv').open('w') as f:
  w=csv.writer(f);w.writerow(['sparse','bound','one_ready','orig_ns','lab_ns','paired_pct','faster']);w.writerows(output)
 print('faster',sum(z[5]<0 for z in output),'strong',sum(z[6]>=12 for z in output))
if __name__=='__main__':
 if 'only' not in sys.argv:run()
 summary()
