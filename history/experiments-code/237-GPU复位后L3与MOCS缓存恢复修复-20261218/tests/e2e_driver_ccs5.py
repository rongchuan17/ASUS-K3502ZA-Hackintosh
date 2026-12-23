from pathlib import Path
import subprocess as sp

src = Path('source/kern_gen11.cpp').read_text()
def get(a, z):
    p = src.index(a)
    return src[p:src.index(z, p)]

parts = [
    get('static int gRecOn =', 'int gXeGtAdaptive ='),
    get('static void xeSibTailBeforeSubmit(', 'static uint64_t xeCs5Submit('),
    get('uint32_t gRec801Seen =', 'uint64_t gXeFwHoldNs'),
    get('static uint64_t gRecPostSerial =', '// Called under gFwGraceLock.'),
    get('static inline bool xeRecList(', '// ─── xe/gpurec2'),
    get('#include "ASUSSharedResetOrder.hpp"', 'static bool xeRecResubmitPendingIfDropped('),
    get('static bool xeRecResetGraphicsEngine(void *ring, void *ctx) {', '// Route installer (called from processKext)'),
]
code = Path('tests/e2e_driver_ccs5.cpp').read_text().replace('/*DRIVER*/', '\n'.join(parts))
Path('tmp/e2e_driver_ccs5.cpp').write_text(code)

sp.run(['clang', '-arch', 'x86_64', '-c', 'tmp/local.s', '-o', 'tmp/local.o'], check=True)
for mode, flags in [
    ('O2', ['-O2']),
    ('ASAN_UBSAN', ['-O1', '-fsanitize=address,undefined', '-fno-sanitize-recover=all']),
]:
    print(f'=== e2e_driver_ccs5 ({mode}) ===', flush=True)
    exe = f'tmp/e2e_driver_ccs5-{mode}'
    sp.run([
        'clang++', '-arch', 'x86_64', '-std=c++17', '-Wall', '-Wextra', '-Werror',
        '-Wno-unused-variable', '-Wno-unused-function', '-Isource', *flags,
        'tmp/e2e_driver_ccs5.cpp', 'tmp/local.o', '-o', exe,
    ], check=True)
    sp.run([exe], check=True)
