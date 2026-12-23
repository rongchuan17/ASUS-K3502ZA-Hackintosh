from run import *
from refine import new
h.versions['428']=new
def build_test():
 orig=(prev/'工具/lifecycle.m').read_text().split('#ifdef MEASURE')[0]
 orig=sub(orig,'static void submit(id self,SEL cmd){','''static int transition=-1;
static void submit(id self,SEL cmd){''')
 orig=sub(orig,'if(b->mode==2)@throw fault;', '''if(transition>=0)b->state=(MTLCommandBufferStatus)transition;
    if(b->mode==2)@throw fault;''')
 code=(t/'nested.m').read_text()
 code=sub(code,'if(VER>=427)assert(!wrong&&!miss&&!skipped);','if(VER>=427)assert(!wrong&&!miss&&!skipped);')
 code=sub(code,'if(s==MTLCommandBufferStatusError){','if(s==MTLCommandBufferStatusError && VER!=428){')
 code=sub(code,'assert(leak==(VER>=427?0:10)&&preserved==60);','assert(leak==(VER>=427?0:10)&&preserved==(VER==428?70:60));')
 code=sub(code,'b->mode=2;b->state=MTLCommandBufferStatusError;', 'b->mode=2;b->state=MTLCommandBufferStatusNotEnqueued;transition=MTLCommandBufferStatusError;')
 code=sub(code,'int main(void){', (t/'matrix.m').read_text()+'\nint main(void){')
 code=sub(code,'nested();failed();delayed();','nested();failed();matrix();delayed();')
 return orig+code
if __name__=='__main__':
 with tempfile.TemporaryDirectory(dir=r) as tmp:
  folder=Path(tmp);test=folder/'transition.m';test.write_text(build_test())
  for v in ['417','426','427','428']:
   for checked in (False,True):
    tag='transition-'+v+('-checked' if checked else '-fast')
    out=h.run(h.compile_case(folder,v,test,checked=checked))
    (a/(tag+'.log')).write_text(out);print(tag,out,flush=True)
