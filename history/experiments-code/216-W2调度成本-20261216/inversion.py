from credit import *
from activity import jobs,events
e=events(sys.argv[1]+'/events.bin')
for i,z in enumerate(Q[:-1]):
 if z[4]!='no_credit_unprobed' or Q[i+1][2:4]!=[0,1]:continue
 t=z[1];start=Q[i-3][1];end=Q[i+2][1]
 print('selection',z[0],t,'gap',Q[i+1][1]-t,'window',start-t,end-t)
 print('q',[(r[1]-t,r[2:5],b[r[0]][4:],r[-1]) for r in Q[i-3:i+3]])
 print('push',[(t0-t,du) for k,t0,_,du in d['q7']['push']['rows'] if start<t0<=end])
 print('display',[(t0-t,kind) for k,t0,kind,du in d['q7']['display']['rows'] if start<t0<=end])
 for k in (0,1):
  print(k,[(round(x-t),round(y-t),h) for x,y,h in jobs(e[k]) if start<y and x<end])
