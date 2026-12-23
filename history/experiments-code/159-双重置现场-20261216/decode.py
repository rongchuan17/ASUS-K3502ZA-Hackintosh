from struct import unpack_from as get
from pathlib import Path
from epochs import parse
wake=list(parse(Path('wake-epoch-v1.bin').read_bytes()))[-1][2]
def records(tag,magic,size):
 b=Path(tag+'-v1.bin').read_bytes()
 m,v,cap,n,s=get('<5I',b)
 assert (m,v,cap,s)==(magic,1,8,size) and n<=cap
 for i in range(n):yield b[32+i*s:32+(i+1)*s]
def t(x):return round((x-wake)/1e9,6)
def slots(r,o):return ''.join('1' if x else '-' for x in get('<4Q',r,o))
for r in records('ui-timeout',0x31474955,352):
 seq,idx,start=get('<IIQ',r)
 assert seq==get('<I',r,348)[0]
 print(seq,idx,t(start),t(get('<Q',r,88)[0]),[get('<8I',r,o)[4:7] for o in (56,136)],'active',get('<4I',r,240),slots(r,200),'ctx',get('<4I',r,280),get('<4I',r,320),'result',get('<QI',r,336))
for r in records('gpu-reset',0x31525047,384):
 assert get('<I',r)==get('<I',r,376)
 print('reset',get('<6I',r),*[t(x) for x in get('<QQ',r,40)])
 for o in range(56,376,64):print(get('<4I',r,o),slots(r,o+24))
b=Path('timeout-stranded-diag-v1.bin').read_bytes()
for i in range(get('<I',b,12)[0]):
 ts,*row=get('<Q18I',b,64+80*i)
 print('stranded',t(ts),row)
b=Path('cross-wait-v1.bin').read_bytes()
assert get('<4I',b)==(0x31574358,1,176,1)
for o in (32,104):print('cross',t(get('<Q',b,o)[0]),get('<8I',b,o+8),get('<8I',b,o+40))
from struct import iter_unpack
from collections import Counter
for f in ('bcs-wake-source-v1.bin','bcs-recent-v1.bin'):
 b=Path(f).read_bytes()
 _,_,cap,n,_,fr,idx,_=get('<8I',b)
 assert fr==1
 rows=sorted(iter_unpack('<IIQIIIIII',b[32:]))
 assert [r[0] for r in rows]==[r[-1] for r in rows]==list(range(n-cap+1,n+1))
 print(f,idx,t(rows[0][2]),Counter((r[1],r[3]) for r in rows).most_common(12))
 for seq,k,ts,e,*a in rows[-9:]:print(t(ts),k,e,a[:-1])
