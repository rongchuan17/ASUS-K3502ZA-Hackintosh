import plistlib,struct,subprocess,json
d=plistlib.loads(subprocess.check_output(['ioreg','-a','-l','-d','1']))
b=(d[0] if type(d)==list else d)['asus-bcs-wake-source-v1']
m,v,cap,n,size,freeze,idx,stamp=struct.unpack_from('<8I',b)
assert (m,v,size,freeze)==(0x31535742,1,40,1)
a=[]; hits=[]; hist={}
for i in range(max(n-cap,0),n):
 j,code,ns,eng,x,y,z,w,end=struct.unpack_from('<IIQ6I',b,32+i%cap*40)
 if j!=i+1 or j!=end:continue
 hist[code]=hist.get(code,0)+1
 if code in (1030,1031,1032,1033) and ns>=370785200000:a.append([ns,code,eng,x,None,z if code in (1030,1033) else None])
 if code in [5000,5001,9000]:a.append([ns,code,eng,x,y,z,w])
 if 19905 in (x,y,z,w) or 19906 in (x,y,z,w):hits.append([ns,code,eng,[t if t in (19905,19906) else None for t in (x,y,z,w)]])
print(json.dumps(dict(power=a,stamp_candidates=hits,counts=hist),indent=2))
