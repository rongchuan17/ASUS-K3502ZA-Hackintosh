"""Extract actual production guard/runtime functions and execute detached stubs."""
from pathlib import Path
import json,subprocess,hashlib
ROOT=Path(__file__).resolve().parent
source=(ROOT/'project/src/NootedGreen/kern_gen11.cpp').read_text()
at=source.index('__attribute__((noinline)) unsigned long Gen11::stopGraphicsEngine(void *that)')
start=source.index('\t// Exact native shutdown callers',at)
end=source.index('\tstatic int   v63ResetCount',start)
guard=source[start:end];assert guard.count('FunctionCast(')==1 and 'return nativeResult;' in guard
(ROOT/'guard-under-test.inc').write_text(guard)
runtime=(ROOT/'ASUSStopContractRuntime.hpp').read_text()
head=runtime[runtime.index('static uintptr_t pendingBase'):runtime.index('struct Status')]
body=runtime[runtime.index('static ASUSStopContract::Reason enter'):runtime.rindex('\n}')]
(ROOT/'runtime-functions-under-test.inc').write_text('namespace ASUSStopContractRuntime {\n'+head+body+'\n}\n')
image=ROOT.parents[1]/'asus-upgrade-20261029/backup/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics'
fixture=ROOT.parent/'stop-poweroff-guard-v1/checks/TGL-aux-text-ANALYSIS-ONLY.bin'
assert fixture.is_file()
logs=[]
exe=ROOT/'test-contract'
commands=[['/usr/bin/clang++','-std=c++17','-O2','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer',str(ROOT/'test-contract.cpp'),'-o',str(exe)],*[ [str(exe),str(path)] for path in [image,fixture]]]
for argv in commands:
    run=subprocess.run(argv,capture_output=True,text=True,timeout=60)
    logs.append({'argv':argv,'returncode':run.returncode,'stdout':run.stdout,'stderr':run.stderr})
    (ROOT/'host-commands.json').write_text(json.dumps(logs,indent=2)+'\n')
    assert run.returncode==0 and not run.stderr,run.stderr or run.stdout
results=[json.loads(row['stdout']) for row in logs[1:]]
assert all(row['pass'] and not row['hardware_io'] for row in results)
proof={'pass':True,'sanitizers':['AddressSanitizer','UndefinedBehaviorSanitizer'],
       'fixtures':[{'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in [image,fixture]],
       'fixture_results':results,
       'compiled_guard_differential_cases':sum(x['compiled_guard_differential_cases'] for x in results),
       'native_call_entry_jump_executions':sum(x['native_call_entry_jump_executions'] for x in results),
       'native_mode_tail_jump_executions':sum(x['native_mode_tail_jump_executions'] for x in results),
       'tested_source_sha256':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [ROOT/'ASUSStopContractPlan.hpp',ROOT/'ASUSStopContractRuntime.hpp',ROOT/'guard-under-test.inc',ROOT/'runtime-functions-under-test.inc',ROOT/'test-contract.cpp']},
       'actual_native_stop_body_executed':False,'hardware_qualified':False,'power_actions':[],'EFI_writes':[]}
(ROOT/'host-result.json').write_text(json.dumps(proof,indent=2)+'\n')
print(json.dumps({k:proof[k] for k in ['pass','compiled_guard_differential_cases','native_call_entry_jump_executions','native_mode_tail_jump_executions']}))
