from pathlib import Path
import json,hashlib,re,subprocess,collections
sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
base=next(Path('..').glob('44-*/候选/kernel-v9bf'))
def manifest(root):return {str(p.relative_to(root)):sha(p) for p in root.rglob('*') if p.is_file()}
a=manifest(base/'source')
assert hashlib.sha256(json.dumps(a,sort_keys=True,separators=(',',':')).encode()).hexdigest()=='1885e7915a396e52755ef4601cf275ae571bfefe6c84e1112bb38529abb599a5'
def warnings(root):return collections.Counter(re.findall(r'warning: ([^\\]+)',(root/'log.json').read_text()))
w=warnings(base/'candidate-build-v2')
for variant in ['bcs','rcs','rcs3']:
 p=Path('候选')/variant
 b=p/'candidate-build'
 k=next(b.glob('*.kext'))
 subprocess.run(['codesign','--verify','--strict','--deep',str(k)],check=True)
 result=json.loads((b/'result.json').read_text())
 assert sha(next((k/'Contents/MacOS').iterdir()))==result['sha256']
 m=manifest(p/'source')
 assert m==json.loads((b/'source-manifest-after.json').read_text())
 delta={x for x in a.keys()|m.keys() if a.get(x)!=m.get(x)}
 assert delta=={'kern_gen11.cpp','ASUSBcsVisibility.hpp' if variant=='bcs' else 'ASUSRcsPriSched.hpp'}
 assert warnings(b)==w
 print(variant,len(m),sorted(delta),sum(w.values()),result['module_uuid'],result['sha256'])
