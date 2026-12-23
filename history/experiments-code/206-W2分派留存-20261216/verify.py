import subprocess as sp,hashlib,json
from pathlib import Path
baseline=next(Path('..').glob('199-*/候选/w2/checked'))
def verify(folder):
 binary,=folder.glob('*.kext/Contents/MacOS/NootedGreen')
 meta=json.load(open(folder/'result.json'))
 assert not meta['installed'] and meta['source_manifest_unchanged']
 assert hashlib.sha256(binary.read_bytes()).hexdigest()==meta['sha256']
 assert meta['module_uuid'] in sp.check_output(['dwarfdump','--uuid',binary],text=True)
 sp.run(['codesign','--verify','--deep','--strict',str(binary.parents[2])],check=True)
 if folder!=baseline:
  assert b'xe-q8-rcs' in binary.read_bytes() and b'asus-ccs-timeout-v2' in binary.read_bytes() and b'q6-q7-w1-q8-w2-b6' in binary.read_bytes() and b'asus-bcs-dispatch-v1' in binary.read_bytes()
  manifests=[json.load(open(folder/f)) for f in meta['source_manifests']]
  assert all(m==manifests[0] for m in manifests)
  source=folder.parent/'source'
  assert manifests[0]=={str(p.relative_to(source)):hashlib.sha256(p.read_bytes()).hexdigest() for p in source.rglob('*') if p.is_file()}
 imports=sorted(sp.check_output(['nm','-uj',binary],text=True).splitlines())
 print(folder.name,meta['module_uuid'],meta['warning_count'],len(imports))
 return imports,meta['warning_count']
a=verify(baseline)
for f in ('candidate-build','checked'):assert a==verify(Path('候选/b6')/f)
