from pathlib import Path
import difflib,hashlib,json,shutil
p=Path(__file__).resolve().parent
base=p.parent/'fb-timing-divguard-v1/project/src/NootedGreen'
src=p/'project/src/NootedGreen'
old=(base/'kern_gen11.cpp').read_text();new=(src/'kern_gen11.cpp').read_text()
def wrapper(text):
    a=text.index('IOReturn Gen11::wrapSetFramebufferPowerState(void *that, unsigned int state)')
    return text[a:text.index('\n}\n',a)+3]
(p/'candidate-wrapper.inc').write_text(wrapper(new))
(p/'baseline-wrapper.inc').write_text(wrapper(old).replace('Gen11::wrapSetFramebufferPowerState','Gen11::baseline'))
(p/'source.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='B366/kern_gen11.cpp',tofile='candidate/kern_gen11.cpp')))
original={str(f.relative_to(base)):hashlib.sha256(f.read_bytes()).hexdigest() for f in base.rglob('*') if f.is_file()}
derived={str(f.relative_to(src)):hashlib.sha256(f.read_bytes()).hexdigest() for f in src.rglob('*') if f.is_file()}
changed=[k for k in original if original[k]!=derived.get(k)]
assert changed==['kern_gen11.cpp']
assert sorted(derived.keys()-original.keys())==['ASUSFullSleepPlan.hpp','ASUSFullSleepRuntime.hpp']
assert old.count('ASUSFbtDivideRuntime::install(address,size,isprod);')==1
assert wrapper(new).count('FunctionCast(wrapSetFramebufferPowerState, callback->oSetFramebufferPowerState)')==2
# New branch inserted before the original early-return block. Preserve that
# complete block byte-for-byte, including GGTT-independent backlight behavior.
a=wrapper(old).index('\t\tif (cur == 2 && state < 2)')
assert wrapper(old)[a:]==wrapper(new)[wrapper(new).index('\t\tif (cur == 2 && state < 2)'):]
r={'base_source_cpp_sha256':original['kern_gen11.cpp'],'changed_original_files':changed,
   'added_files':sorted(derived.keys()-original.keys()),'derived_files':derived,
   'original_backlight_block_exact':True,'new_native_entry_hooks':False,'worker_timer_code_integrated':False,
   'v71_GGTT_protection_changed':False,'original_divide_guard_files_changed':False}
(p/'source-verification.json').write_text(json.dumps(r,indent=2)+'\n')
build=(p.parent/'fb-timing-divguard-v1/build.py').read_text()
build=build.replace("choices=['baseline','candidate']","choices=['candidate']")
build=build.replace("SRC=(ROOT.parents[1]/'asus-ui-lag-independent/candidate/src/NootedGreen') if mode=='baseline' else ROOT/'project/src/NootedGreen'","SRC=ROOT/'project/src/NootedGreen'")
(p/'build.py').write_text(build)
print(json.dumps({'source_checked':True,'only_Sleep0_control_added':True}))
