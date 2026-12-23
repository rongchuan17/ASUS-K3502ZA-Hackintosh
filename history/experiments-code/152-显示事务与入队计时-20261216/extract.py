from pathlib import Path
s=Path('候选/q7/source/kern_gen11.cpp').read_text()
out=s[s.index('#include "AsusQ7.hpp"'):s.index('// xe/scheddiag',s.index('#include "AsusQ7.hpp"'))]
out+=s[s.index('static uint64_t xeS5Push('):s.index('static uint64_t xeS5Notify(')]
Path('wrappers.inc').write_text(out)
