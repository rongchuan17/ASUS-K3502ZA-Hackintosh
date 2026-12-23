from bounded import *
from test import methods
import tempfile, cost
def runall():
 check((limited/'source/ASUSRcsPriSched.hpp').read_bytes()==(rot/'source/ASUSRcsPriSched.hpp').read_bytes(),'same rcs')
 check(methods(limited)[1]==methods(rot)[1],'same base')
 for path,tag in [(ref,'before'),(limited,'after')]:
  (a2/(tag+'-wait.inc')).write_text(methods(path)[0])
 code=sub((t/'wait.cpp').read_text(),'if(!(z.mask&~z.seen&(1ULL<<p)))continue;', '''if(!(z.mask&~z.seen&(1ULL<<p)))continue;
   if((z.seen&~u.mask) && !(u.mask&(1ULL<<p)))continue;''')
 code=sub(code,'assert(run(true).n==64);','''auto dense=run(true);assert(dense.n==3&&dense.mask==~0ULL);
 u={3,12,8,0,true,false,false,1,0};
 auto partial=run(true);assert(partial.n==3&&!partial.selected&&partial.mask==8);
 u.mask=partial.mask|16;u.add=0;
 auto next=run(true);assert(next.selected==8);
 puts("two arrivals: second retained; selected with next simulated dispatch");''')
 code=sub(code,'uint64_t add=i%3?(1ULL<<(rnd()%64))&~m:0;', 'uint64_t add=i%3?((i%7?1ULL<<(rnd()%64):rnd())&~m):0;')
 code=sub(code,'if(!add){stable++;assert(y.same(x));}', '''assert(y.n<=__builtin_popcountll(m)+1);
  assert(__builtin_popcountll(y.seen&~m)<=1);
  // The fixture injects new work only if the first native attempt misses.
  const uint64_t actuallyAdded=(y.n==1 && y.selected)?0:add;
  assert(!((m|actuallyAdded)&~y.seen&~y.mask));
  if(!add){stable++;assert(y.same(x));}''')
 code=sub(code,'max_dense=64','two_to_dense=3')
 (a2/'bounded.cpp').write_text(code)
 with tempfile.TemporaryDirectory(dir=r) as tmp:
  exe=Path(tmp)/'wait'
  for mode,opt in [('fast',['-O2']),('checked',['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all'])]:
   sp.run(['/usr/bin/clang++','-std=c++17','-I',limited/'source',*opt,a2/'bounded.cpp','-o',exe],check=True)
   result=sp.check_output([exe],text=True,timeout=40)
   print(result);(a2/(mode+'.log')).write_text(result)
 cost.a=a2;cost.rot=limited
 cost.test();cost.summarize(True)
if __name__=='__main__':runall()
