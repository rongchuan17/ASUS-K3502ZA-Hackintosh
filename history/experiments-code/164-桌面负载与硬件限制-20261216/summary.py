import json,statistics as st,sys,collections
x=[json.loads(l) for l in open(sys.argv[1])]
print('samples',len(x))
for k in x[0]:
 if k.startswith('GPU LIMIT') and any(r[k] for r in x):print(k,collections.Counter(r[k] for r in x))
def stats(k,a):print(k,*[round(v,3) for v in (min(a),st.median(a),max(a))])
stats('T',[a['temperature'] for a in x])
stats('read ms',[(a['end']-a['start'])/1e6 for a in x])
for k in ('pkg','ia','gt'):
 watts=[((b[k]-a[k])%2**32)*1e9/2**a['unit']/(b['sensorEnd']-a['sensorEnd']) for a,b in zip(x,x[1:])]
 stats(k,watts)
