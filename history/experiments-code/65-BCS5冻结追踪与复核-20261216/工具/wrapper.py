from pathlib import Path
s=Path('候选/bcs/source/kern_gen11.cpp').read_text()
s=s[s.index('static uint64_t xeCsbDetail(void *that, uint32_t *out'): ]
s=s[:s.index('    auto *traceDesc=')]+'    return r;\n}\n'
assert s.count('FunctionCast(')==1
Path('证据/wrapper.cpp').write_text(Path('工具/wrapper.in').read_text().replace('/*HOOK*/',s))
p=Path('证据/wrapper.cpp')
full=Path('候选/bcs/source/kern_gen11.cpp').read_text()
stub=full[full.index('static void asusWakeSourceEvent('):full.index('static void asusBcsSubmitEvent(')]
p.write_text(p.read_text().replace('/*EVENT*/',stub))
