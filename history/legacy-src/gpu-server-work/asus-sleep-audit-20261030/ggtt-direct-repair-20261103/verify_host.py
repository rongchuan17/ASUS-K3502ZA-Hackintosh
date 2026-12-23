"""Compile and execute production policy/cache with userspace stand-ins only."""
from pathlib import Path
import json
import subprocess
import sys

HERE=Path(__file__).resolve().parent
mode=sys.argv[1]
assert mode in ('asan','tsan')
base=HERE.parent/'fb-timing-divguard-v1/project/src/NootedGreen/kern_gen11.cpp'
text=base.read_text()
start=text.index('\t\t// Zero DW0-DW79',text.index('uint64_t Gen11::IGHardwareContextinitWithOptions'))
end=text.index('\n\t\tasm volatile("sfence"',start)
body=text[start:end]
assert body.count('ap[')==14 and 'for (int i = 0; i < 80; i++)' in body
(HERE/'legacy-repair-under-test.inc').write_text('static void legacyRepair(volatile uint32_t *ap,uint32_t rcsStart,uint32_t rcsCtl){\nif(ap[1]!=0x00ffffffU)return;\nif(!rcsStart)rcsStart=0x402eb000U;\n'+body+'\n}\n')
runtime=(HERE/'DirectLrcaRuntime.inc').read_text()
profile=runtime[runtime.index('static bool directNativeProfile('):runtime.index('static void directContextFree(')]
(HERE/'profile-under-test.inc').write_text(profile)
exe=HERE/('test-direct-'+mode)
san='address,undefined' if mode=='asan' else 'thread'
image=HERE.parent.parent/'asus-upgrade-20261029/backup/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics'
logs=[]
for argv in [['/usr/bin/clang++','-std=c++17','-O1','-g','-pthread','-fsanitize='+san,'-fno-omit-frame-pointer',str(HERE/'test-direct.cpp'),'-o',str(exe)],[str(exe),str(image)]]:
    p=subprocess.run(argv,capture_output=True,text=True,timeout=60)
    logs.append({'argv':argv,'returncode':p.returncode,'stdout':p.stdout,'stderr':p.stderr})
    (HERE/(mode+'-commands.json')).write_text(json.dumps(logs,indent=2)+'\n')
    assert p.returncode==0,p.stderr or p.stdout
result=json.loads(p.stdout);assert result['all_passed']
(HERE/(mode+'-result.json')).write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result))
