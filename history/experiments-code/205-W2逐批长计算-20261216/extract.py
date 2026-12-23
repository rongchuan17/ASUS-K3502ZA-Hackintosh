from pathlib import Path
s=next(Path('..').glob('199-*/候选/w2/source/kern_gen11.cpp')).read_text()
def extract(a,b):
 i=s.index(a);return s[i:s.index(b,i)]
p=extract('static uint64_t xeCsbDetail(void *that, uint32_t *out','    auto *traceDesc=')+'    return r;\n}\n'
p+=extract('static bool xeCsbEventoInvalido(', '// xe/csbresync')
p+=extract('static bool xeCsbResync(', 'static inline void xeGtRecordA2I(')
p+=extract('static void xeCsbA2I(void *that, const uint32_t *e) {','static void xeCsbPreempt(')
assert p.count('FunctionCast(')==3
Path('dispatch.inc').write_text(p)
