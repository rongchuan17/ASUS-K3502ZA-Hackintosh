from credit import *
from activity import events,jobs
t=next(v[1] for v in Q if v[0]==815475)
e=events(sys.argv[1]+'/events.bin')
for k in ['push','display']:
 print(k,sorted((s-t,kind,cost) for i,s,kind,cost in d['q7'][k]['rows'] if -30000<=s-t<=45000))
for k in range(3):
 print('jobs',k,[(round(a-t),round(b-t),h) for a,b,h in jobs(e[k]) if -30000<=a-t<=45000])
print('Q5+6')
for r in Q:
 if -30000<=r[1]-t<=45000:print(r[0],r[1]-t,r[2:5],r[5]>>12,r[6],b[r[0]][4:7])
print('Q8',[(i,s-t,dur,changed) for i,s,dur,cost,changed in d['q8'] if -30000<=s-t<=45000])
