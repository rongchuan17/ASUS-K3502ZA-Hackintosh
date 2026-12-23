from pathlib import Path
s=Path('候选/q9/source/kern_gen11.cpp').read_text()
with open('wrappers.hpp','w') as f:
 for name in ['xeS5Push','xeRbWriteStamp','xeRbSemPoll','xeRbSubmit']:
  p=s.index('static uint64_t '+name+'(')
  f.write(s[p:s.index('\n}',p)+2]+'\n')
