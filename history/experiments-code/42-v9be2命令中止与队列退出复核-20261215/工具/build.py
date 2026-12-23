from pathlib import Path
import hashlib,shutil,subprocess as sp,difflib,json
r=Path(__file__).resolve().parents[1];a=r/'证据';t=r/'工具';root=r.parent
prev=next(root.glob('37-v9be2用户态*'));base=prev/'候选/metal-v426'
current=next((root/'07-增量诊断').glob('20261214-v9bb-审计19*/userland-v9mtlinitfix-v417'))
dst=r/'候选/metal-v427'
lib='libv9mtlinitfix.dylib';system=Path('/Library/GPUBundles/V9AV1')/lib
def check(ok,msg):
 if not ok:raise ValueError(msg)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def sub(s,x,y,n=1):
 check(s.count(x)==n,x);return s.replace(x,y)
def check_current():
 check(sha(current/lib)==sha(system)=='cb9234403711f18bd500b5bc197cce92537b56bea094332b8586f7bf3131ed88','baseline')
 for line in (prev/'SHA256SUMS.txt').read_text().splitlines():
  h,name=line.split('  ',1);check(sha(prev/name)==h,name)
def create():
 check_current()
 f='queue-candidate.m'
 s=old=(base/'source'/f).read_text()
 s=sub(s,'v4.26 render snapshot candidate','v4.27 scoped handoff candidate')
 s=sub(s,'"v4.26"','"v4.27"')
 s=sub(s,'V9MTL_V426_FORCE','V9MTL_V427_FORCE')
 s=sub(s,'typedef struct { uint64_t ticket; } DeferredQueueSubmit;', '''// The outer API only acknowledges its receiver. A different deferred CB
// submitted on this thread must not consume or overwrite that acknowledgement.
typedef struct { uint64_t ticket; void *owner; } DeferredQueueSubmit;''')
 s=sub(s,'DeferredQueueSubmit act={0}, *prev=t_deferred_submit;', 'DeferredQueueSubmit act={0,(void *)self}, *prev=t_deferred_submit;',2)
 s=sub(s,'} else if (t_deferred_submit) t_deferred_submit->ticket=ticket;', '''} else if (t_deferred_submit && t_deferred_submit->owner==(void *)self)
        t_deferred_submit->ticket=ticket;''')
 s=sub(s,'static void hook_cb_commit(id self, SEL cmd) {','''// Failure of a host operation does not tell us the GPU result. Release only
// the exact bookkeeping ticket when the command itself reports terminal Error.
// Never wait here, manufacture completion, suppress exceptions, or call user code
// under the tracking lock. Real completion and teardown may race this cleanup.
static void drop_terminal_error_ticket(id cb,uint64_t ticket) {
    if (!ticket) return;
    BOOL failed=NO;
    @try {
        failed=([(id<MTLCommandBuffer>)cb status]==MTLCommandBufferStatusError);
    } @catch (id ignored) {
        return;
    }
    if (failed) complete_q_inflight(ticket);
}
static void hook_cb_commit(id self, SEL cmd) {''')
 s=sub(s,'''    call_native_commit_preserving_tls(self,cmd);
    if (wake) {''','''    @try { call_native_commit_preserving_tls(self,cmd); }
    @catch (id error) {
        drop_terminal_error_ticket(self,ticket);
        @throw;
    }
    if (wake) {''')
 for method in ['g_orig_cb_commitAndWait(self,cmd)','g_orig_cb_commitAndWaitDeadline(self,cmd,deadline)']:
  key='    @try { result='+method+'; }'
  s=sub(s,key,key+'''
    @catch (id error) {
        drop_terminal_error_ticket(self,act.ticket);
        @throw;
    }''')
 s=sub(s,'    if (result && act.ticket) publish_q_inflight(act.ticket);','''    if (result && act.ticket) publish_q_inflight(act.ticket);
    else if (!result && act.ticket) drop_terminal_error_ticket(self,act.ticket);''',2)
 check(not dst.exists(),'preserve')
 shutil.copytree(base/'source',dst/'source');q=dst/'source'/f;q.write_text(s)
 (dst/'v426-v427.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True),'a/'+f,'b/'+f)))
 cmd=['/usr/bin/clang','-O2','-dynamiclib','-fblocks','-fno-objc-arc','-framework','Foundation','-framework','IOSurface','-framework','Metal','-framework','CoreFoundation','-install_name',str(system),q,'-o',dst/lib]
 sp.run(cmd,check=True)
 for args in [['-s','-','--force'],['--verify','--strict']]:sp.run(['/usr/bin/codesign',*args,dst/lib],check=True)
 print(sha(dst/lib))
if __name__=='__main__':create()
