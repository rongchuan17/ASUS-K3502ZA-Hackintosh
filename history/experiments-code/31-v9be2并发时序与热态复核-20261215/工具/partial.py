"""Recheck available receipts without creating a complete acceptance."""
from accept import audit,load,sha,check,Path,table,out
d=out/'reference'
for path,digest in load(d/'hashes.json').items():
 check(sha(Path(path))==digest,'changed tool')
result=[audit(p) for p in sorted(d.glob('[1-8][AC].json'))]
check([r['tag'] for r in result]==['1A','2C','3C','4A','5A','6C'],'unexpected receipts')
table(d/'partial.csv',result)
for r in result:print(*[r[k] for k in ['tag','he','hv','p50','p99','queue99','peak','valid','strict','first_margin','last_margin','passed']])
