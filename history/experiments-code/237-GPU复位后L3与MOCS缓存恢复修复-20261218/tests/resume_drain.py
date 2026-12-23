from pathlib import Path
import subprocess as sp

src = Path('source/ASUSUiTimeoutDiag.hpp').read_text()
def between(a, b):
    p = src.index(a)
    return src[p:src.index(b, p)]

tpl = Path('tests/resume_drain.cpp').read_text()
code = (
    tpl
    .replace('/*STRUCTS*/', between('struct Stamp {', 'struct Buffer {'))
    .replace('/*STAMP*/', between('static void stamp(', 'static void context('))
    .replace('/*BRIDGE*/', between('namespace Recovery =', '// Single writer (owner)'))
)
Path('tmp/resume_drain.cpp').write_text(code)

for mode, flags in [
    ('O2', ['-O2']),
    ('ASAN_UBSAN', ['-O1', '-fsanitize=address,undefined', '-fno-sanitize-recover=all']),
]:
    print(f'=== resume_drain ({mode}) ===', flush=True)
    exe = f'tmp/resume_drain-{mode}'
    sp.run([
        'clang++', '-std=c++17', '-Wall', '-Wextra', '-Werror',
        '-Isource', *flags, 'tmp/resume_drain.cpp', '-o', exe,
    ], check=True)
    sp.run([exe], check=True)
