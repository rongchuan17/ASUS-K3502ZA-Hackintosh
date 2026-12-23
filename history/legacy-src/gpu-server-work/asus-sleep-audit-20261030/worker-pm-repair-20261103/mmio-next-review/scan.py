"""Lexical candidate set only. No live machine, EFI or power access."""
from pathlib import Path
import hashlib,importlib.util,json

HERE=Path(__file__).resolve().parent
AUDIT=HERE.parents[1]
SOURCE=AUDIT/'ggtt-direct-repair-20261103/project/src/NootedGreen/kern_gen11.cpp'
PIN='c769186992cfb0b4ad155f47ab41cd97271ea6e2ed5b0a8396588f0bed521cac'
assert hashlib.sha256(SOURCE.read_bytes()).hexdigest()==PIN,'source changed: re-review first'
spec=importlib.util.spec_from_file_location('inventory',HERE.parent/'inventory/inventory.py')
inventory=importlib.util.module_from_spec(spec);spec.loader.exec_module(inventory)
source=SOURCE.read_text();code=inventory.mask_noncode(source)
primitives={'readReg32','writeReg32','wrapReadRegister32','wrapWriteRegister32',
            'intel_de_rmw','intel_de_read','intel_de_write','forceWake',
            'xeForceWakePub','pollRegister','adlpDcExit'}
entries=[]
for span in inventory.function_spans(source,code):
    calls=inventory.calls_in(source,code,span['body_start'],span['end'])
    hits=[v for v in calls if v['name'].split('::')[-1] in primitives]
    if hits:entries.append({k:span[k] for k in ['name','line_start','line_end','sha256']}|
                           {'hardware_primitive_calls':hits})
result={'source':str(SOURCE),'source_sha256':PIN,'functions':entries,
        'not_a_complete_native_reachability_proof':True,
        'limitations':['Primitives passed as function pointers, macro accesses and native calls are not completely resolved.',
                       'Includes disabled and startup-only paths; source appearance is not current execution.',
                       'DirectLrcaRuntime.inc is separately reviewed in report, not parsed as primary source here.']}
(HERE/'lexical-hardware-functions.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
assert len(entries)==64
print(json.dumps({'lexical_hardware_functions':len(entries),'source_pin_verified':True,'live_access':False}))
