from chain import *
def compare(names):
 seen=set();rows=sum([examine(n,seen) for n in names],[])
 for late in (False,True):
  a=[r for r in rows if r[0]==late]
  h=[r for r in a if r[1]<8333]
  if not a: continue
  print('late',late,'matched',len(a),'before deadline',len(h),'check before completion',sum(r[2]<0 for r in a),'median',st.median(r[2] for r in a),'950-1250us',sum(950<=r[2]<=1250 for r in a))
  for name,g in [('all',a),('early',h)]:
   print(name,'intervening',sum(any(delta>0 and rem>0 for delta,age,rem,ch in r[3]) for r in g),'cross',sum(r[1]+r[2]>=8333 for r in g),'lag>500',sum(r[2]>500 for r in g))
if __name__=='__main__':compare(sys.argv[1:])
