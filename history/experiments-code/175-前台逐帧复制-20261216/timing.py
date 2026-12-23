import sys,statistics as st
for n in sys.argv[1:]:
 rows=[list(map(float,l.split())) for l in open(n+'.panel')]
 cv=[float(l.split()[1]) for l in open(n+'.err') if l.startswith('T ')]
 for k,a in enumerate((rows[5:24],rows[24:120],rows[120:])):
  a=[r for r in a if r[5]>0];t=[x for x in cv if a[0][0]<=x<=a[-1][0]]
  print(n,k,len(a),round((len(a)-1)/(a[-1][5]-a[0][5]),2),round((len(t)-1)/(t[-1]-t[0]),2),*[round(1000*st.median(r[i]-r[j] for r in a),3) for i,j in [(1,0),(7,1),(2,7),(3,2),(4,3),(5,4)]])
