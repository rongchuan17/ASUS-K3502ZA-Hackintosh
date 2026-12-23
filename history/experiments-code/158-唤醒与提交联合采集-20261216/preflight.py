from observed import *
def validate(d):
 issues=list(d['issues'])
 if d['session']!=json.load(open('boot.json'))['session']:issues.append('new boot, establish baseline')
 if d['rare']['faultCount']:issues.append('Q4 faults '+str(d['rare']['faultCount']))
 for k in ['rcs-idle-wait-timeouts','csb-sem-fix-invalid','csb-sem-fix-abort','rcs-q-no-progress']:
  if d['counters'].get(k)!=0:issues.append(k+'='+str(d['counters'].get(k)))
 v=d['q7']['display']
 if not v['rows'] or v['snapshot_ns']//1000-max(r[1] for r in v['rows'])>2000000:issues.append('no recent display event')
 return issues+d['observations']
if __name__=='__main__':
 for f in sys.argv[1:]:
  print(f,validate(json.load(open(f+'.json'))))
