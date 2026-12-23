import statistics as st,sys
for n in sys.argv[1:]:
 rows=[list(map(int,l.split())) for l in open(n+'.txt')]
 assert len(set(tuple(x[:3]) for x in rows))==len(rows)==576
 for size in sorted(set(r[1] for r in rows)):
  for cold in (True,False):
   g=[r for r in rows if r[1]==size and (r[2]<4)==cold and r[0]>0]
   print(size,cold,len(g),*[round(v/1000,2) for col in list(zip(*g))[3:] for v in [st.median(col),sorted(col)[int(.95*len(col))]]])
