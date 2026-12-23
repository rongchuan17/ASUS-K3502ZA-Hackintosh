from pathlib import Path
import importlib.util,plistlib,tempfile,shutil,json
r=Path(__file__).resolve().parent
native_copy=shutil.copyfile
for mode in ['archive','text']:
 fixture=Path(tempfile.mkdtemp(prefix='asus-bcs-v8-collector-'))
 for f in ['decode-batch.py','decode-image.py']:shutil.copyfile(r/f,fixture/f)
 spec=importlib.util.spec_from_file_location('collector_'+mode,r/'collect-image.py');c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c);c.__file__=str(fixture/'collect-image.py')
 batch=(r/'synthetic-batch.bin').read_bytes();data={'asus-bcs-build':'SYNTHETIC-TEST','asus-bcs-batch-copy':True,'asus-bcs-batch-v8':batch}
 def run(args):
  if args[0]=='/usr/sbin/ioreg':
   if '-a' in args:return (0,plistlib.dumps(data),b'') if mode=='archive' else (1,b'',b'synthetic fallback')
   return 0, ('"asus-bcs-build" = "SYNTHETIC-TEST"\n"asus-bcs-batch-copy" = Yes\n"asus-bcs-batch-v8" = <'+batch.hex()+'>').encode(),b''
  return 0,b'SYNTHETIC-TEST',b''
 c.run=run;c.shutil.copyfile=lambda *_:None
 c.main();shutil.copyfile=native_copy;dest=next(fixture.glob('live-*'));s=json.loads((dest/'collection-status.json').read_text());b=json.loads((dest/'batch-payload.json').read_text())
 assert s['batch_trace_present'] and s['batch_copy_available'] is True and b['records'][0]['full_payload']
 print(mode,'collector integration: PASS')
