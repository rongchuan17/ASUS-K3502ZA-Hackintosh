from pathlib import Path
import re
e=Path(__file__).resolve().parents[1]/'证据'
s=(e/'v418-regression/v418_regression.log').read_text()
raw=re.split(r'^=== ([^ ]+) rc=0 ok=True .*? ===\n',s,flags=re.M)
assert len(raw)==39
j=e/'details';j.mkdir(exist_ok=True)
for name,body in zip(raw[1::2],raw[2::2]):
 assert re.fullmatch(r'[a-zA-Z0-9_:.\-]+',name)
 (j/(name.replace(':','-')+'.log')).write_text(body.strip()+'\n')
import csv,json,re
from pathlib import Path
o=Path(__file__).resolve().parents[1];e=o/'证据';j=e/'details'
out={}
for n,fields in [('edges',['blit_bad','compute_bad']),('managed',['bad_blit','bad_compute'])]:
 rows=list(csv.DictReader((j/(n+'.log')).open()))
 assert rows and all(int(row[k])==0 for row in rows for k in fields)
 out[n]=len(rows)
for n in ('depth','stencil'):
 logs=list(j.glob(n+'-*.log'))
 assert len(logs)==(4 if n=='depth' else 3)
 for p in logs:
  s=p.read_text()
  assert 'result=PASS' in s and 'guard_failed=0' in s and (n!='stencil' or 'errors=0' in s)
 out[n]=len(logs)
for n,txt in [('test_v411_clear_extended','grid_cases=578 total_fails=0'),('test_v24_mipmap_full','cases=16 pixels_channels_checked=5903 fails=0'),('test_v411_resources_extended','EXTENDED_RESOURCES_SUMMARY fails=0'),('test_hdr10_xq_syphon_v46','failedCases=0'),('test_p202_resource_sync','under_drains=0 px_errors=0 cb_errors=0'),('test_v410_sync_edges','frames=30 errors=0')]:
 assert txt in (j/(n+'.log')).read_text()
 out[n]=txt
print(out)
(e/'details.json').write_text(json.dumps(out,indent=2)+'\n')
