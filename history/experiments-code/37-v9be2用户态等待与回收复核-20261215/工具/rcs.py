from build import *
fast=r/'候选/metal-v426'
if __name__=='__main__':
 check(not fast.exists(),'existing')
 shutil.copytree(dst/'source',fast/'source')
 f=fast/'source/queue-candidate.m'
 s=old=f.read_text()
 s=sub(s,'v4.25 queue handoff candidate','v4.26 render snapshot candidate')
 s=sub(s,'"v4.25"','"v4.26"')
 s=sub(s,'"V9MTL_V425_FORCE"','"V9MTL_V426_FORCE"')
 s=sub(s,'''static void hook_cb_commit(id self, SEL cmd) {
    flush_dependency_tail(self);
    CbTrackSlot snap;
    if (!get_cb_snapshot(self,&snap)) {
        call_native_commit_preserving_tls(self,cmd);return;
    }''','''// For an ordinary RCS buffer with no queue barrier, the dependency-tail
// predicate cannot request a drain. Check and retain the snapshot under the
// same lock. The subsequent reservation and opposite-engine check still run.
static bool plain_render_snapshot(id cb, CbTrackSlot *out) {
    if (!cb || t_in_preinit || is_enginesync_disabled_live()) return false;
    os_unfair_lock_lock(&g_eng_lock);
    CbTrackSlot *s=find_or_alloc_cb_locked((void*)cb,NULL,false,NULL,NULL);
    const bool plain=s && s->q && s->engine==ENGINE_RCS &&
        s->engine_mask==(1u<<ENGINE_RCS) && !s->has_ccs_dirty &&
        !s->has_ev_wait && !s->explicitly_enqueued && !s->enqueue_order &&
        !s->is_signal_only && !s->needs_split_wait && !s->has_tail_bcs_sync &&
        !s->has_overflow_managed_write && !queue_has_dependency_hazard_locked(s->q,(void*)cb);
    if (plain) {
        *out=*s;
        for (uint8_t m=0;m<out->managed_count;m++) {
            if (out->managed_writes[m]) CFRetain((CFTypeRef)out->managed_writes[m]);
        }
    }
    os_unfair_lock_unlock(&g_eng_lock);
    return plain;
}

static void hook_cb_commit(id self, SEL cmd) {
    CbTrackSlot snap;
    if (!plain_render_snapshot(self,&snap)) {
        flush_dependency_tail(self);
        if (!get_cb_snapshot(self,&snap)) {
            call_native_commit_preserving_tls(self,cmd);return;
        }
    }''')
 f.write_text(s)
 (fast/'v425-v426.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True),fromfile='a/source/queue-candidate.m',tofile='b/source/queue-candidate.m')))
 sp.run(['/usr/bin/clang','-O2','-dynamiclib','-fblocks','-fno-objc-arc','-framework','Foundation','-framework','IOSurface','-framework','Metal','-framework','CoreFoundation','-install_name',str(system),f,'-o',fast/lib],check=True)
 for args in [['-s','-','--force'],['--verify','--strict']]:sp.run(['/usr/bin/codesign',*args,fast/lib],check=True)
 check(exports(fast/lib)==exports(system)==exports(prev/lib),'exports')
 print(json.dumps(dict(exports=len(exports(system)),system=sha(system),candidate=sha(fast/lib),prior=sha(dst/lib),installed=False,source=sha(f)),indent=2))
