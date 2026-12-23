from pathlib import Path
import json,plistlib,runpy,tempfile,sys,contextlib,io,types,shutil
from unittest.mock import patch
p=Path(__file__).resolve().parent;expected=json.loads((p/'expected-baseline.json').read_text());fixture=(p/'host-fixture.bin').read_bytes();results=[]
for mode in ['valid_fixture','wrong_module','missing_property','unstable_property']:
 task=Path(tempfile.mkdtemp(prefix='asus-rtc-collector-host-',dir='/private/tmp'))
 for n in ['collect.py','expected-baseline.json']:shutil.copyfile(p/n,task/n)
 roots=0
 def mock_run(args,**kwargs):
  global roots
  if args[0].endswith('sysctl'):
   body='kern.bootsessionuuid: HOST-FIXTURE-NOT-HARDWARE\nkern.uuid: '+expected['kernel_uuid']+'\nkern.bootargs: '+' '.join(expected['boot_args'])+'\n'
   data=body.encode()
  elif args[0].endswith('kmutil'):
   body='\n'.join(k+' '+v for k,v in expected['modules'].items());data=body.replace('16B3FEDE','BAD00000').encode() if mode=='wrong_module' else body.encode()
  else:
   roots+=1;root=dict(expected['properties']);raw=fixture
   if mode=='unstable_property' and roots==2:raw=raw[:64+7*24+8]+b'\x1e'+raw[64+7*24+9:]
   if mode!='missing_property':root['asus-rtc-start-observer-v1']=raw
   data=plistlib.dumps(root)
  return types.SimpleNamespace(stdout=data,stderr=b'',returncode=0)
 with patch('subprocess.run',mock_run),contextlib.redirect_stdout(io.StringIO()):runpy.run_path(str(task/'collect.py'),run_name='__main__')
 f=next(task.glob('collected-*/result.json'));r=json.loads(f.read_text());wanted=mode=='valid_fixture';assert r['qualification_checks_pass']==wanted,(mode,r)
 results.append({'case':mode,'passed':True,'hardware':False})
(p/'collector-host-tests.json').write_text(json.dumps(results,indent=2)+'\n');print('PASS: four collector fixtures including identity and unstable-data rejection; no hardware calls')
