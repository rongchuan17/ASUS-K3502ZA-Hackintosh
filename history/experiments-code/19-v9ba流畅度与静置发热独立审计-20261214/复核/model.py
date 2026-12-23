"""Try one deadline adjustment only on a temporary header in an offline simulation."""
import subprocess,tempfile
from pathlib import Path
f=Path(__file__).resolve().parent
src=next((f.parents[1]/'07-增量诊断').glob('20261214-v9ba-审计*'))/'kernel-v9ba/source'
p=src/'ASUSFwGracePolicy.hpp'
with tempfile.TemporaryDirectory() as directory:
 t=Path(directory);x=p.read_text()
 orig='armDeadline = earliestHeldDeadlineLocked(st);'
 assert x.count(orig)==1
 (t/p.name).write_text(x.replace(orig,orig+'\n            if (armDeadline <= nowNs) armDeadline = nowNs + kMinTimerRearmNs;'))
 subprocess.run(['clang++','-std=c++17','-fsanitize=address,undefined','-I',t,'-I',src,f/'policy.cpp','-o',t/'sim'],check=True)
 s=subprocess.check_output([t/'sim'],text=True);print(s)
 assert s.count('held@1s=0')==7
