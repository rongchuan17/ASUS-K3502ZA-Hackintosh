import json,sys
n,i=next((line.split()[0],int(line.split()[1])) for line in open('meter.log') if '14.503' in line)
r=[list(map(int,l.split())) for l in open(n+'.txt') if int(l.split()[0])==i]
t=min(x[6] for x in r)/1e3
d=json.load(open(n+'-after.json'))
print(n,i,t)
for x in r:
 print(x[2],*[round(y/1e3-t) for y in x[6:12]])
print('wait',[(round(b-t),round(e-t),h,s) for b,e,h,s in d['trace']['intervals_us'] if b<t+22000 and e>t-4000])
print('phase',[(round(b-t),u,c,h,v,o) for b,u,c,h,v,o in d['phase']['events'] if t-4000<b<t+22000])
print('q',[(round(x[1]-t),x[2],x[3]) for x in d['choices']['rows'] if t-4000<x[1]<t+22000])
print('frame',[(round(x[5]*1e6-t),round(x[10]*1e6-t)) for x in [list(map(float,l.split())) for l in open(n+'.panel')] if t-20000<x[5]*1e6<t+42000])
