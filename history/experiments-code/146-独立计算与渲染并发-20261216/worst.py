import json
n='x1'
d=json.load(open(n+'-after.json'))
r=sorted([list(map(int,l.split())) for l in open(n+'.txt') if l.startswith('10 ')],key=lambda x:x[6])
t=r[0][6]/1000
for x in r[:22]:print(x[2],*[round(y/1e3-t) for y in x[6:12]])
print('q6',[(x[1]-round(t),x[3],x[4]) for x in d['q6']['rows'] if t-5000<x[1]<t+16500])
print('trace',[(round(a-t),round(b-t),e,s) for a,b,e,s in d['trace']['intervals_us'] if a<t+16500 and b>t-5000])
print('phase',[(round(a-t),u,c,e,v,m) for a,u,c,e,v,m in d['phase']['events'] if t-5000<a<t+16500])
print('frames',[(round(x[5]*1e6-t),round(x[10]*1e6-t)) for x in [list(map(float,l.split())) for l in open(n+'.panel')] if -18000<x[5]*1e6-t<40000])
