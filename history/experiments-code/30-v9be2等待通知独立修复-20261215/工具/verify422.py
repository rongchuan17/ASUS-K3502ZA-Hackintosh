"""Check the measured configuration, version and regression contracts before archiving."""
from context import *
import hashlib
def data(path):
 with path.open() as f:return list(csv.DictReader(f))
def verify_outputs():
 check(sha(candidate)==digest,'build')
 sp.run(['/usr/bin/codesign','--verify','--strict',candidate],check=True)
 check(sha(Path('/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib'))=='cb9234403711f18bd500b5bc197cce92537b56bea094332b8586f7bf3131ed88','system library')
 start=load(out/'initial.json');last=load(out/'final.json')
 check(last['mode']==start['mode']==standard and '120.00Hz' in last['hz'],'mode')
 for s in [start['state'],load(out/'end.json')['state'],last['state'],load(out/'reference/final.json'),load(out/'extras/final.json')]:
  rt=s['runtime_details']
  check(s['install_status']==s['runtime_status']=='PASS' and s['install_details']==start['state']['install_details'],'runtime')
  check(rt['boot_session']==boot and rt['loaded_uuid'].upper()==post.uid and rt['build_tag']==post.tag,'identity')
  check(len(rt['zero_counters'])==10 and not any(rt['zero_counters'].values()) and not rt['reports']['current_boot'],'health')
 reg=load(out/'v422-regression/v422_regression.json')
 check(reg['passed']==reg['total']==len(reg['results'])==19 and reg['dylib']==str(candidate) and not reg['failures'] and all(x['ok'] for x in reg['results']),'regression')
 check(load(out/'extras/extra.json')['all_passed'],'p104/p203')
 for group in ['drawing','disjoint','mixed','timeline']:
  for r in data(out/group/'results.csv'):
   ver='v4.17' if r['arm']=='A' else 'v4.22'
   log=(out/group/(r['tag']+'.log')).read_text()
   check(re.findall(r'v9mtlinitfix (v[0-9.]+):[^ ]+ pid=\d+\] installed hooks',log)==[ver],'identity')
  print(group,'version tags ok')
 s=data(out/'reference/audit.csv')
 check(len(s)==8,'rounds')
 for q in s:
  log=(out/'reference'/(q['tag']+'.log')).read_text()
  check(re.findall(r'v9mtlinitfix (v[0-9.]+):[^ ]+ pid=\d+\] installed hooks',log)==[q['version']]*(1 if q['load']=='quiet' else 2),'version')
 delta={k:v-start['state']['queues'][k] for k,v in last['state']['queues'].items()}
 check(all(v>=0 for v in delta.values()),'continuity')
 print('queue increments',delta)
 print('reference',sum(q['passed']=='True' for q in s),'of',len(s))
 print('candidate',digest)
 print('system',last['hz'],last['mode'])
if __name__=='__main__':verify_outputs()
