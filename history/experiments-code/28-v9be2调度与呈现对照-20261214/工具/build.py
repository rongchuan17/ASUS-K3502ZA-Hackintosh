"""Diagnostic only, no changes to the native benchmark or scoring."""
from base import *
import difflib
original=h/'trace.m'
s=original.read_text()
i=s.index('                    } else if (mode == 12 || mode == 13) {')
k=s.index('                    } else if (mode == 7 || mode == 11) {',i)
new=s[:i]+'''                    } else if (mode == 12 || mode == 13) {
                        // Keep each submitted frame on its own CV target, independent of
                        // earlier presentation callbacks, dropped frames or rendering latency.
                        const double fixed = m->target + 1.5 * period;
                        m->finalPresentAt = fixed;
                        [c presentDrawable:dr atTime:fixed];
'''+s[k:]
dest=tool/'phase.m'
dest.write_text(new)
(tool/'phase.diff').write_text(''.join(difflib.unified_diff(s.splitlines(True),new.splitlines(True),'trace.m','phase.m')))
sp.run(['/usr/bin/clang','-O2','-fobjc-arc','-fblocks',dest,'-o',tool/'fixed',*[a for n in ['AppKit','CoreVideo','Metal','QuartzCore','CoreGraphics','Foundation'] for a in ('-framework',n)]],check=True)
print(sha(original),sha(dest),sha(tool/'fixed'))
