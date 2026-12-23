from pathlib import Path
import subprocess as sp
o=Path(__file__).resolve().parents[1];f=o/'工具'
p=next((o.parent/'07-增量诊断').glob('20261214-v9ba-审计18*/tests/test_p104_gen_workload_v3.mm'))
s=p.read_text()
assert s.count('constexpr int kBG = 4;')==1
for n in [1,2,4]:
 path=f/('p104q%d.mm'%n);path.write_text(s.replace('constexpr int kBG = 4;',f'constexpr int kBG = {n};'))
 sp.run(['/usr/bin/clang++','-O2','-std=c++17','-fobjc-arc',path,'-framework','Foundation','-framework','Metal','-framework','IOKit','-o',path.with_suffix('')],check=True)
 sp.run([path.with_suffix(''),'--selftest-counters'],check=True)
