import json,sys,collections
def read(path):
 d=json.load(open(path+'.json'))
 assert d['expectedUUID']=='3FA58F7C-2BF2-32F2-B379-F196386EC016' and not d['issues'] and d['session']!='003245D6-29B1-43A8-AEAF-6DFFC3E1AE87'
 return d
a=read(sys.argv[1])
for name in sys.argv[2:]:
 b=read(name)
 assert a['session']==b['session']
 delta=[b['gt1'][k]-a['gt1'][k] for k in ('decisions','heavy','drops','stale','changed')]
 assert min(delta)>=0
 start=a['choices']['now'];end=b['choices']['now']
 rows=[r for r in b['gt1']['records'] if start<=end-((end-r[0])%(1<<40))<=end]
 print(name,delta,'event candidates',len(rows),'changed',collections.Counter(r[1] for r in rows if r[-1]),'rare',b['rare']['faultCount']-a['rare']['faultCount'])
 a=b
