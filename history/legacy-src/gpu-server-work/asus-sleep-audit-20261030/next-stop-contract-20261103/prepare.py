"""One-time local overlay; preserves the entire original stop body after a guard."""
from pathlib import Path
import hashlib,json,shutil,difflib
ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent/'ggtt-direct-repair-20261103/project'
SRC=ROOT/'project/src/NootedGreen'
manifest=json.loads((ROOT/'input-manifest.json').read_text())
digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert {str(p.relative_to(BASE)):digest(p) for p in BASE.rglob('*') if p.is_file()}==manifest['baseline_source_sha256']
path=SRC/'kern_gen11.cpp';old=path.read_text();assert 'ASUSStopContract' not in old
changes=[
 ('#include "ASUSFbtDivideInstall.hpp"\n','#include "ASUSFbtDivideInstall.hpp"\n#include "ASUSStopContractRuntime.hpp"\n'),
 ('\t\tauto *activeKext = (kextG11HWTA.loadIndex == index) ? &kextG11HWTA : &kextG11HWT;\n','\t\tauto *activeKext = (kextG11HWTA.loadIndex == index) ? &kextG11HWTA : &kextG11HWT;\n\t\tASUSStopContractRuntime::prepare(address,size);\n'),
 ('\t\tPANIC_COND(!RouteRequestPlus::routeAll(patcher, index, requests, address, size), "ngreen","Failed to route symbols");\n',
  '\t\tPANIC_COND(!RouteRequestPlus::routeAll(patcher, index, requests, address, size), "ngreen","Failed to route symbols");\n\t\tASUSStopContractRuntime::enableAfterRoutes(patcher.getError()==KernelPatcher::Error::NoError && this->ostopGraphicsEngine!=0);\n'),
 ('unsigned long Gen11::stopGraphicsEngine(void *that)\n{\n','__attribute__((noinline)) unsigned long Gen11::stopGraphicsEngine(void *that)\n{\n'
  '\t// Exact native shutdown callers must preserve the original stop contract.\n'
  '\t// Capture frame0 here, before calling any helper or original trampoline.\n'
  '\tconst auto nativeStopReason=ASUSStopContractRuntime::enter(\n'
  '\t\treinterpret_cast<uintptr_t>(__builtin_return_address(0)));\n'
  '\tif(nativeStopReason!=ASUSStopContract::Legacy){\n'
  '\t\tASUSStopContractRuntime::called();\n'
  '\t\tconst unsigned long nativeResult=FunctionCast(stopGraphicsEngine,callback->ostopGraphicsEngine)(that);\n'
  '\t\tASUSStopContractRuntime::returned(nativeStopReason,nativeResult);\n'
  '\t\treturn nativeResult;\n'
  '\t}\n')]
new=old
for a,b in changes:
 assert new.count(a)==1,(a,new.count(a));new=new.replace(a,b)
path.write_text(new)
for name in ['ASUSStopContractPlan.hpp','ASUSStopContractRuntime.hpp']:shutil.copyfile(ROOT/name,SRC/name)
(ROOT/'source-edits.json').write_text(json.dumps(changes,indent=2)+'\n')
(ROOT/'source.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='qualified-direct/kern_gen11.cpp',tofile='stop-contract/kern_gen11.cpp')))
print(json.dumps({'only_original_cpp_modified':True,'new_headers':2,'native_hooks_added':0,'power_actions':[]}))
