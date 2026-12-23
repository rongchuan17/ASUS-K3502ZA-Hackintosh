import json,sys
from pathlib import Path
def check(path):
 ref=json.load(open('boot/health.json'));d=json.load(open(path))
 assert d['session']==ref['session'] and d['expectedUUID']==ref['expectedUUID']=='470C0F62-EF88-3059-ACFB-E28CDF9CE8A9'
 assert not d['issues'] and not d['observations'] and not d['w2'] and not d['rare']['faultCount'] and not d['q9']['drops']
 assert not any(d['counters'][k] for k in ['gpu-reset-diag-count','rcs-q-no-progress','bcs5-count','slot1-changed','ctx1-init-invalid','ctx1-slot-invalid'])
 print(path,d['time'],d['q9'],d['phase']['calls'])
 return d
if __name__=='__main__':
 for name in sys.argv[1:]:check(name)
