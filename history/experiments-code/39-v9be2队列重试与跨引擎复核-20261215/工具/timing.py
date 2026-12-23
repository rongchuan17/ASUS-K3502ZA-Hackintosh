from prepare import *
import csv,statistics as st
dest=a/'rotate' if 'rotate' in sys.argv else a
def table(fname,rows):
 with (dest/fname).open('w') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
if __name__=='__main__':
 rws=list(csv.DictReader((dest/'timings.csv').open()))
 check(len(rws)==896,'count')
 summary=[]
 for sparse,n,active in sorted(set((z["sparse"],int(z['bound']),z['one_ready']) for z in rws)):
  subrows=[z for z in rws if z["sparse"]==sparse and int(z['bound'])==n and z['one_ready']==active]
  def med(k,i=None):
   vals=[float(z['ns_per_call']) for z in subrows if z['order']==k and (i is None or int(z['block'])==i)]
   check(len(vals)==(16 if i is None else 2),'blocks');return st.median(vals)
  rate=[100*(med('B',i)/med('A',i)-1) for i in range(8)]
  row=dict(sparse=int(sparse),bound=n,one_ready=int(active),orig_ns=round(med('A'),2),lab_ns=round(med('B'),2),paired_pct=round(st.median(rate),2),faster=sum(x<0 for x in rate))
  summary.append(row);print(*row.values())
 table('summary.csv',summary)
