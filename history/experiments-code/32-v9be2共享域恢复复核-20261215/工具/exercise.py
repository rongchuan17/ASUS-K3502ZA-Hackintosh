from pathlib import Path
import subprocess as sp,tempfile
root=Path(__file__).resolve().parents[1]
lab=root/'候选/kernel-v9be2-ccs/source'
orig=next(root.parent.glob('26-v9be系统级*'))/'候选/kernel-v9be2/source'
def extract(folder,ns):
 s=(folder/'kern_gen11.cpp').read_text()
 a=s.index('static void xeRecWriteList(' if ns=='orig' else 'struct XeRecReadback')
 b=s.index('\n}',a)+2
 c=s.index('if (ret && gdrst && lost) {',b)
 e=s.index('gRecSibRestores++;',c)
 return 'namespace '+ns+' {\n'+s[a:b]+"""
uint32_t run(uint32_t pre,uint32_t post,bool ret,ASUSResetPendingReplay::ResetClass cls,int own,uint64_t sn) {
 auto d=ASUSResetPendingReplay::evaluateSharedDomainReset(cls,pre,post);
 bool gdrst=d.confirmedGdrst,lost=d.sibLost;
 [[maybe_unused]] bool confirmedReset=cls==ASUSResetPendingReplay::ResetClass::ConfirmedReset;
 [[maybe_unused]] int sib=1-own;
 [[maybe_unused]] bool gRecGoodOk[2]={};
 [[maybe_unused]] uint32_t gRecGood[2][4]={};
 uint32_t ccsReadback=0,snap[]={pre,0x26,0x70,0x38};
 uint8_t sd[1]={},acc[1]={},mmio[1]={};
 """+s[c:e]+"""
 }
 return ccsReadback;
}
}
"""
with tempfile.TemporaryDirectory(dir=root) as temp:
 d=Path(temp)
 src=extract(orig,'orig')+extract(lab,'lab')
 (d/'subjects.inc').write_text(src)
 (root/'证据/subjects.txt').write_text(src)
 for label,opts in [('release',['-O2']),('sanitized',['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all'])]:
  sp.run(['/usr/bin/clang++','-std=c++17','-Wall','-Wextra','-Werror',*opts,'-I'+str(lab),'-I'+str(d),root/'工具/exercise.cpp','-o',d/label],check=True)
  p=sp.run([d/label],capture_output=True,text=True)
  print(label,p.stdout,p.stderr[:320])
  p.check_returncode()
