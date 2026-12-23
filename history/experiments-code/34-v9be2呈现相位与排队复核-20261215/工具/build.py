"""Build an independent instrument; never run the display path."""
from pathlib import Path
import subprocess as sp,difflib,hashlib
r=Path(__file__).resolve().parents[1];dst=r/'候选'
o=next(r.parent.glob('27-v9be呈现时序*'))/'工具/trace.m'
s=old=o.read_text()
if hashlib.sha256(o.read_bytes()).hexdigest()!='ddeb4ddcc2a89281b8412cd3b0d98a83e1f3e8a85374f01329f9ce96ef4f1c8c':raise ValueError('reference source')
def sub(a,b):
 global s
 if s.count(a)!=1:raise ValueError(a)
 s=s.replace(a,b)
sub('mode == 11 || mode == 12 || mode == 13);','mode == 11 || mode == 12 || mode == 13 || mode == 14);')
sub('if (csvPath && mode == 12) {','if (csvPath && (mode == 12 || mode == 14)) {')
sub('} else if (mode == 12 || mode == 13) {','} else if (mode == 12 || mode == 13 || mode == 14) {')
sub('__block double pllLastAnc = 0.0;','__block double pllLastAnc = 0.0;\n            __block double pllSeen = 0.0;')
sub('if (anc > pllLastAnc) {\n                                    ancChanged = 1;', '''if (anc > pllLastAnc && (mode != 14 || anc > pllSeen)) {
                                    if (mode == 14) pllSeen = anc;
                                    ancChanged = 1;''')
sub('if (cycles >= 120.0 && ((long long)llround(cycles) % 2) == 0) {','''if (mode == 14) {
                                                // Estimate from an actual span, independent of run age.
                                                double elapsed = anc - pllLastAnc;
                                                double n = round(elapsed / pllPeriod);
                                                if (n >= 120.0) {
                                                    double observed = elapsed / n;
                                                    if (isfinite(observed) && fabs(observed - period) < 0.00005) {
                                                        double updated = 0.9 * pllPeriod + 0.1 * observed;
                                                        // Keep the current anchor's absolute phase continuous.
                                                        pllOrigin += cycles * (pllPeriod - updated);
                                                        pllPeriod = updated;
                                                    }
                                                    pllLastAnc = anc;
                                                }
                                            } else if (cycles >= 120.0 && ((long long)llround(cycles) % 2) == 0) {''')
s='// Diagnostic 14 keeps phase continuous. Preserve mode 12 for acceptance.\n'+s
p=dst/'phase-control.m';p.write_text(s)
(dst/'trace-to-control.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True),fromfile='a/trace.m',tofile='b/trace.m')))
sp.run(['/usr/bin/clang','-O2','-fobjc-arc','-fblocks',p,'-o',dst/'phase-control',*[a for n in ['AppKit','CoreVideo','Metal','QuartzCore','CoreGraphics','Foundation'] for a in ('-framework',n)]],check=True)
for x in [o,p,dst/'phase-control']:print(hashlib.sha256(x.read_bytes()).hexdigest(),x.name)
