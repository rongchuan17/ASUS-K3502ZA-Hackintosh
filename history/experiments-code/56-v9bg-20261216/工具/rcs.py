from pathlib import Path
import json,hashlib
p=Path('候选/rcs/source')
a={str(f.relative_to(p)):hashlib.sha256(f.read_bytes()).hexdigest() for f in p.rglob('*') if f.is_file()}
assert hashlib.sha256(json.dumps(a,sort_keys=True,separators=(',',':')).encode()).hexdigest()=='1885e7915a396e52755ef4601cf275ae571bfefe6c84e1112bb38529abb599a5'
s=Path('工具/fair.py').read_text().replace('候选/fair','候选/rcs').replace('V9bgFair.kext','V9bf2Rcs1.kext').replace('v9bg-index-recovery','v9bf2-full-audit-opt').replace('v9bg-fair','v9bf2-rcs1')
exec(s,{})
assert (p/'ASUSRcsPriSched.hpp').read_bytes()==Path('候选/fair/source/ASUSRcsPriSched.hpp').read_bytes()
