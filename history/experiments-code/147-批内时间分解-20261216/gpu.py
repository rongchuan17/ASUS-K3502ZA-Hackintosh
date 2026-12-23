import sys,statistics as st
for n in sys.argv[1:]:
 rows=[list(map(int,l.split())) for l in open(n+'.txt')][32:]
 for lane in (0,1):
  a=[x for x in rows if x[2]//16==lane]
  print(n,lane,len(a),'GPU before kernel end',sum(x[13]<x[9] for x in a),'GPU end after complete',sum(x[14]>x[11] for x in a),'GPU start before scheduled',sum(x[13]<x[10] for x in a),'median us',*[round(st.median((x[j]-x[i])/1000 for x in a),1) for i,j in [(8,9),(9,13),(13,14),(14,11)]])
