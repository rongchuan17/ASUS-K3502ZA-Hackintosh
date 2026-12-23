"""Prepare opt-in source review. No EFI/config/power operation."""
from pathlib import Path
import difflib
import hashlib
import json
import shutil

HERE=Path(__file__).resolve().parent
SRC=HERE/'project/src/NootedGreen'
input_manifest=json.loads((HERE/'input-manifest.json').read_text())
for name,wanted in input_manifest['input_source_sha256'].items():
    p=HERE/'project'/name
    assert hashlib.sha256(p.read_bytes()).hexdigest()==wanted,('source drift or second preparation',name)
cpp=SRC/'kern_gen11.cpp'; old=cpp.read_text(); new=old


def replace(a,b):
    global new
    assert new.count(a)==1,(a[:100],new.count(a))
    new=new.replace(a,b)


replace('#include "kern_gen11.hpp"\n', '#include "kern_gen11.hpp"\n#include "RetainedBufferSlot.hpp"\n#include "ASUSDirectLrca.hpp"\n#include "DirectLrcaTransactions.hpp"\nstatic void initDirectLrca();\n')
replace('void Gen11::init() {\n\tcallback = this;', 'void Gen11::init() {\n\tcallback = this;\n    initDirectLrca();')
replace('static mach_vm_address_t gOrgRestoreSafe = 0, gSmbGetVA = 0;\n',
        'static mach_vm_address_t gOrgRestoreSafe = 0, gSmbGetVA = 0;\n#include "DirectLrcaRuntime.inc"\n')
replace('void Gen11::xeLrcaRepair(const char *tag)\n{',
        'void Gen11::xeLrcaRepair(const char *tag)\n{\n    if (gDirectRequested) { directLrcaReset(); return; }')
replace('if (engType != 0) return ret;  // only repair RCS (case 0)',
        'if (engType != 0) return ret;  // only repair RCS (case 0)\n    if (gDirectRequested) { directLrcaInit(that); return ret; }')
replace('if (engType != 0) return ctx;\n\tcb->lastRCSCtx = ctx;',
        'if (engType != 0) return ctx;\n    if (gDirectRequested) { directLrcaWith(ctx); return ctx; }\n\tcb->lastRCSCtx = ctx;')
anchor='if (!SolveRequestPlus::solveAll(patcher, index, poshSolve, address, size)) { patcher.clearError(); IOLog("XeNG POSH: getVirtualAddress nao resolvido\\n"); }'
replace(anchor,anchor+'\n            installDirectProfile(patcher,index,address,size);')
cpp.write_text(new)
hpp=SRC/'kern_gen11.hpp';h= hpp.read_text()
anchor='\tstatic void xeLrcaRepair(const char *tag);'
assert h.count(anchor)==1
h=h.replace(anchor,anchor+'''
    static volatile uint32_t *directLrcaSource(void *buffer);
    static bool directLrcaContext(void *ctx,void *&buffer);
    static void directLrcaInit(void *ctx);
    static void directLrcaCopy(void *buffer,uint64_t ticket);
    static void directLrcaWith(void *ctx);
    static void directLrcaReset();''')
hpp.write_text(h)
for name in ['RetainedBufferSlot.hpp','ASUSDirectLrca.hpp','DirectLrcaTransactions.hpp','DirectLrcaRuntime.inc']:
    shutil.copyfile(HERE/name,SRC/name)
(HERE/'source.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='owned-review/kern_gen11.cpp',tofile='direct-review/kern_gen11.cpp')))
result={'base':'B366 without timer ownership changes','opt_in':'-ngreenasusdirectlrca','new_native_hooks':['IGHardwareContext::free'],'GGTT_zero_writes_in_direct_functions':False,
        'retained_source_buffer':True,'new_physical_mapping':False,'source_SHA256':hashlib.sha256(cpp.read_bytes()).hexdigest(),
        'native_PM_binding':False,'cache_context_free_bound':True,'installable':False,'installed':False,'power_actions':[]}
(HERE/'source-preparation.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result))
