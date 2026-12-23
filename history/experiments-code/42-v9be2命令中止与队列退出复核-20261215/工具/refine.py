from build import *
new=r/'候选/metal-v428'
def refine():
 check_current();f='queue-candidate.m'
 s=(dst/'source'/f).read_text()
 s=sub(s,'v4.27 scoped handoff candidate','v4.28 error transition candidate')
 s=sub(s,'"v4.27"','"v4.28"')
 s=sub(s,'V9MTL_V427_FORCE','V9MTL_V428_FORCE')
 s=sub(s,'uint64_t ticket; void *owner;', 'uint64_t ticket; void *owner; bool initial;')
 s=sub(s,'act={0,(void *)self}', 'act={0,(void *)self,false}',2)
 s=sub(s,'static void drop_terminal_error_ticket(id cb,uint64_t ticket) {','''// An error already visible before the call cannot establish a transition
// on this ticket. Unknown, committed and terminal states remain untouched.
static bool can_track_error_transition(id cb) {
    @try {
        MTLCommandBufferStatus s=[(id<MTLCommandBuffer>)cb status];
        return s==MTLCommandBufferStatusNotEnqueued || s==MTLCommandBufferStatusEnqueued;
    } @catch (id ignored) { return false; }
}
static void drop_terminal_error_ticket(id cb,uint64_t ticket) {''')
 s=sub(s,'    @try { call_native_commit_preserving_tls(self,cmd); }','''    const bool initial=ticket && can_track_error_transition(self);
    @try { call_native_commit_preserving_tls(self,cmd); }''')
 s=sub(s,'        drop_terminal_error_ticket(self,ticket);','        if (initial) drop_terminal_error_ticket(self,ticket);')
 s=sub(s,'''    } else if (t_deferred_submit && t_deferred_submit->owner==(void *)self)
        t_deferred_submit->ticket=ticket;''','''    } else if (t_deferred_submit && t_deferred_submit->owner==(void *)self) {
        t_deferred_submit->ticket=ticket;
        t_deferred_submit->initial=initial;
    }''')
 s=sub(s,'        drop_terminal_error_ticket(self,act.ticket);','        if (act.initial) drop_terminal_error_ticket(self,act.ticket);',2)
 s=sub(s,'else if (!result && act.ticket) drop_terminal_error_ticket','else if (!result && act.initial && act.ticket) drop_terminal_error_ticket',2)
 check(not new.exists(),'preserve')
 shutil.copytree(base/'source',new/'source');q=new/'source'/f;q.write_text(s)
 old=(base/'source'/f).read_text()
 (new/'v426-v428.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True),'a/'+f,'b/'+f)))
 sp.run(['/usr/bin/clang','-O2','-dynamiclib','-fblocks','-fno-objc-arc','-framework','Foundation','-framework','IOSurface','-framework','Metal','-framework','CoreFoundation','-install_name',str(system),q,'-o',new/lib],check=True)
 for args in [['-s','-','--force'],['--verify','--strict']]:sp.run(['/usr/bin/codesign',*args,new/lib],check=True)
 print(sha(new/lib))
if __name__=='__main__':refine()
