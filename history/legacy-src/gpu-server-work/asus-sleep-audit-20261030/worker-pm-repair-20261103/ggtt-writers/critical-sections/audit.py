"""Read-only, source-pinned GGTT borrow critical-section audit. No target execution."""
from pathlib import Path
import hashlib
import json
import re
import runpy
import subprocess
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPAIR = HERE.parents[1]
AUDIT = REPAIR.parent
lex = runpy.run_path(str(REPAIR/'inventory/inventory.py'))
BASE = lex['SOURCE']
REVIEW = REPAIR/'project/src/NootedGreen/kern_gen11.cpp'
base = BASE.read_text()
assert hashlib.sha256(BASE.read_bytes()).hexdigest() == lex['SOURCE_SHA']
review = REVIEW.read_text()
base_code = lex['mask_noncode'](base)
review_code = lex['mask_noncode'](review)
base_fns = {f['name']: f for f in lex['function_spans'](base, base_code)}
review_fns = {f['name']: f for f in lex['function_spans'](review, review_code)}

names = ['Gen11::xeLrcaRepair', 'Gen11::IGHardwareContextinitWithOptions', 'Gen11::IGHardwareContextwithOptions']
rows = []
for name in names:
    f, bf = review_fns[name], base_fns[name]
    body = review[f['start']:f['end']+1]
    assert body == base[bf['start']:bf['end']+1], name+' body has changed; re-review before trusting this report'
    start = review.index('uint32_t saveLo', f['body_start'], f['end'])
    matches = list(re.finditer(r'\bwriteReg32\(0x101008, 0x1\);', review[start:f['end']]))
    assert matches
    end = start + matches[-1].end()
    window = review[start:end]
    code = review_code[start:end]
    log_calls = [{'name': m.group(0).split('(')[0].strip(),
                  'line': lex['lineno'](review, start+m.start())}
                 for m in re.finditer(r'\b(?:SYSLOG|IOLog)\s*\(', code)]
    forbidden = [{'token': m.group(0), 'line': lex['lineno'](review, start+m.start())}
                 for m in re.finditer(r'\b(?:IOMalloc\w*|IOFree|new|mapDeviceMemory\w*|createMapping\w*|FunctionCast|IOSleep|IODelay|thread_block|IOLockLock|IOSimpleLockLock)\b', code)]
    assert not forbidden, (name, forbidden)
    prefix = review[f['body_start']:start]
    prefix_code = review_code[f['body_start']:start]
    prep = [{'kind': 'mapping-preparation', 'line': lex['lineno'](review, f['body_start']+m.start())}
            for m in re.finditer(r'\bsetApertureIfNecessary\s*\(', prefix_code)]
    prep += [{'kind':'cache-writeback-invalidate', 'line':lex['lineno'](review, f['body_start']+m.start())}
             for m in re.finditer(r'\basm\s+volatile\s*\(\s*"wbinvd"', prefix)]
    row = {'function': name, 'review_lines': [lex['lineno'](review,start),lex['lineno'](review,end)],
           'function_sha256': hashlib.sha256(body.encode()).hexdigest(), 'function_identical_to_B366': True,
           'log_calls_inside': log_calls, 'log_call_count':len(log_calls), 'blocking_or_allocation_call_tokens_inside': forbidden,
           'mapping_and_wbinvd_precede_window':prep, 'volatile_aperture_accesses_inside': True,
           'native_callback_inside':False, 'explicit_wait_inside':False,
           'CPU_copy_bound': '96 dwords read and up to 96 written' if 'initWithOptions' not in name else '80 dwords zeroed, 13 LRI/marker stores at most',
           'whole_GPU_quiescence_proven':False}
    rows.append(row)
    (HERE/(name.split('::')[-1]+'.source.txt')).write_text(''.join(f'{i+1:6d} {line}\n' for i,line in enumerate(review.splitlines()) if row['review_lines'][0] <= i+1 <= row['review_lines'][1]))
assert [r['log_call_count'] for r in rows] == [1,4,6]

NG = AUDIT/'full-sleep-zero-v1/review-package/rollback/OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen'
assert hashlib.sha256(NG.read_bytes()).hexdigest() == '337031076c473095ec8ad4efd925a3bc43274423ef8023c3263c379ed858798c'
symbols = {'__ZN5Gen1112xeLrcaRepairEPKc', '__ZN5Gen1132IGHardwareContextinitWithOptionsEPvS0_PKvh', '__ZN5Gen1128IGHardwareContextwithOptionsEPvPKvh'}
asm = subprocess.check_output(['/usr/bin/objdump','--disassemble',str(NG)],text=True)
current = None
out = {}
for line in asm.splitlines():
    m = re.match(r'^[0-9a-f]+ <([^>]+)>:', line)
    if m:
        current = m.group(1) if m.group(1) in symbols else None
        if current: out[current] = [line]
    elif current: out[current].append(line)
assert set(out) == symbols
for name, lines in out.items():
    (HERE/(name+'.asm')).write_text('\n'.join(lines)+'\n')

result = {'scope':'source-and-exact-B366-disassembly-only','review_cpp_sha256':hashlib.sha256(REVIEW.read_bytes()).hexdigest(),
          'baseline_cpp_sha256':lex['SOURCE_SHA'],'baseline_NG_sha256':hashlib.sha256(NG.read_bytes()).hexdigest(),
          'borrowers':rows,'conclusions':{'whole_existing_bodies_safe_for_spinlock':False,
          'bounded_custom_transaction_possible_after_log_extraction_and_direct_BAR_accessor':True,
          'native_writer_or_GPU_exclusion_established':False,'installable':False},
          'main_source_edits':[],'EFI_writes':[],'power_actions':[]}
(HERE/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'borrowers':len(rows),'same_as_B366':True,'log_calls':[len(r['log_calls_inside']) for r in rows],
                  'allocation_mapping_native_wait_tokens_inside':0,'native_code_executed':False}))
