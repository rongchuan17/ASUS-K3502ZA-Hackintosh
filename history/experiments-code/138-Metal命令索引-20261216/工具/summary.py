import statistics as st
for n in (1,4,16,64,256):
 a,b=[[float(t) for m,t in map(str.split,open('证据/'+k+'.log')) if int(m)==n] for k in ['base','new']]
 print(n,len(a),st.median(a),st.median(b),sum(x>y for x,y in zip(a,b)))
