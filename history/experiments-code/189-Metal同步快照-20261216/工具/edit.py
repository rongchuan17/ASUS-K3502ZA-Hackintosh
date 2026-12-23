from pathlib import Path
s=next(Path('..').glob('67-*/候选/source/queue-candidate.m')).read_text()
s=s.replace('"v4.34"','"v4.35"')
i=s.index('static bool get_cb_snapshot(')
j=s.index('static bool take_cb_snapshot(',i)
old=s[i:j]
a=old.index('    *out = *s;')
b=old.index('    os_unfair_lock_unlock',a)
s=s[:i]+'''static inline void copy_cb_snapshot_locked(const CbTrackSlot *s,CbTrackSlot *out) {
'''+old[a:b]+'''}

// Same lock and decision point as get_cb_snapshot. Only the RCS drain
// consumes the retained list. All other decisions return a scalar.
static uint8_t transition_source(id cb,uint8_t target,CbTrackSlot *out) {
    if (!cb) return ENGINE_NONE;
    uint8_t source=ENGINE_NONE;
    os_unfair_lock_lock(&g_eng_lock);
    CbTrackSlot *s=find_or_alloc_cb_locked((void*)cb,NULL,false,NULL,NULL);
    if (s && target==ENGINE_RCS && s->engine==ENGINE_CCS && s->has_ccs_dirty)
        source=ENGINE_CCS;
    else if (s && target==ENGINE_CCS && s->engine==ENGINE_RCS && s->has_rcs_write && out) {
        copy_cb_snapshot_locked(s,out);
        source=ENGINE_RCS;
    }
    os_unfair_lock_unlock(&g_eng_lock);
    return source;
}
'''+old[:a]+'''    copy_cb_snapshot_locked(s,out);
'''+old[b:]+s[j:]
i=s.index('    CbTrackSlot snap;',s.index('static void sync_samecb_engine_transition('))
j=s.index('\n}',i)
s=s[:i]+'''    CbTrackSlot snap;
    uint8_t source=transition_source(cb,targetEngine,&snap);
    if (source==ENGINE_RCS) {
        @try {
            if (drain_rcs_samecb(cb,&snap,via,true,NULL)) clear_cb_rcs_writes_only(cb);
        } @finally { release_cb_snapshot(&snap); }
    } else if (source==ENGINE_CCS) {
        if (drain_ccs_samecb(cb,via,true,NULL)) clear_cb_rcs_writes_only(cb);
    }'''+s[j:]
i=s.index('    CbTrackSlot snap;',s.index('static void drain_ccs_for_present('))
j=s.index('    if (drain_ccs_samecb',i)
s=s[:i]+'''    if (transition_source(cb,ENGINE_RCS,NULL)!=ENGINE_CCS) return;

'''+s[j:]
Path('候选/source/queue-candidate.m').write_text(s)
