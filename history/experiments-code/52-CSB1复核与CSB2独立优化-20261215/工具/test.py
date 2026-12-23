from pathlib import Path
import json,csv,tempfile,subprocess as sp
w=Path(__file__).resolve().parents[1]
src=w/'候选/kernel-v9bf2-csb2/source'
old=next(w.parent.glob('44-*/候选/kernel-v9bf/source'))
def extract(folder):
 s=(folder/'kern_gen11.cpp').read_text()
 def between(a,b):
  pos=s.index(a);return s[pos:s.index(b,pos)]
 f=between('static uint64_t xeCsbDetail(void *that,','// 复用已经读取的原始值')
 check=between('static bool xeCsbEventoInvalido(void','static inline void xeGtRecordA2I(')
 g=between('static void xeCsbA2I(void *that,','if (__atomic_load_n(&gXeCsbHeadFix')
 return f+'return r;}\n'+check+g+'++forwarded;}\n'
rows=[t for t in csv.DictReader((w/'证据/csb.csv').open(encoding='utf-8-sig')) if t['engine']=='0']
assert len(rows)==922
cases=[]
for a,z in zip(rows[::2],rows[1::2]):
 assert a['native_type']=='0x1' and z['native_type']=='0x18'
 cases.append('{'+','.join([a['raw_lo'],a['raw_hi'],z['raw_lo'],z['raw_hi'],z['slot'],a['incoming'],z['native_detail']])+'}')
cpp=(w/'工具/replay.cpp.in').read_text().replace('EXTRACT_OLD',extract(old)).replace('EXTRACT_NEW',extract(src)).replace('CASES',',\n'.join(cases))
ref=next(w.parent.glob('49-*/候选/kernel-v9bf2-csb1/source'))
def rename(x):return x.replace('ASUSRcsCsbSettle','CSB1Reference')
reftext=rename((ref/'ASUSRcsCsbSettle.hpp').read_text().replace('#pragma once','')+ '\nnamespace previous {\n'+extract(ref)+'\n}')
rows2=json.loads((w/'证据/new.json').read_text())
assert len(rows2)==250
cpp=cpp.replace('REF_MODULE',reftext).replace('NEW_ROWS',','.join('{'+','.join(map(str,r))+'}' for r in rows2))
with tempfile.TemporaryDirectory() as td:
 folder=Path(td)
 f=folder/'fixture.cpp';f.write_text(cpp)
 for name,source in [('original-regression',w/'工具/regression.cpp'),('trace-replay',f),('bcs-boundaries',w/'工具/bcs.cpp'),('edges',w/'工具/edges.cpp')]:
  for opts in [['-O2'],['-O1','-g','-fsanitize=address,undefined','-fno-sanitize-recover=all']]:
   print(name,*opts,flush=True)
   sp.run(['/usr/bin/clang++','-std=c++17','-Wno-multichar',*opts,'-I',str(src),str(source),'-o',str(folder/'test')],check=True)
   sp.run([str(folder/'test')],check=True)
