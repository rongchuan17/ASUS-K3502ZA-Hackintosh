from pathlib import Path
s=next(Path('..').glob('67-*/候选/source/queue-candidate.m')).read_text().replace('"v4.34"','"v4.36"')
i=s.index('static bool has_opposite_flight_locked(')
j=s.index('static bool cb_enqueue_is_new(',i)
Path('工具/original.inc').write_text(s[i:j])
s=s[:i]+'''typedef struct { bool opposite, held, blocker, hazard; } TailFacts;
static inline TailFacts tail_facts_locked(void *q,void *self,const CbTrackSlot *snap) {
    TailFacts f={0};
    unsigned match=((snap->engine_mask & (1u<<ENGINE_RCS)) ? (1u<<ENGINE_CCS) : 0) |
                   ((snap->engine_mask & (1u<<ENGINE_CCS)) ? (1u<<ENGINE_RCS) : 0);
    for (const QueueInflightNode *n=g_q_nodes;n;n=n->next) {
        if(n->q!=q || n->cb==self)continue;
        f.opposite |= !!(match & n->engine_mask);
        f.blocker |= !!n->dependency_hazard;
        f.hazard |= n->dependency_hazard || n->enqueue_pending || !n->eligible;
        // Both outputs (dependent, critical) are final. Remaining facts may be partial.
        if(f.opposite && f.blocker)return f;
    }
    const uint64_t order=(snap->engine==ENGINE_RCS && snap->has_rcs_write) ? snap->enqueue_order : 0;
    for (const CbTrackNode *n=g_cb_nodes;n;n=n->next) {
        const CbTrackSlot *other=&n->state;
        if(other->q!=q)continue;
        // Reservation order is checked even for entries not yet explicitly enqueued.
        f.held |= other->enqueue_order && other->enqueue_order<order;
        if(other->cb==self || !other->explicitly_enqueued)continue;
        f.opposite |= !!(match & other->engine_mask);
        f.blocker |= !!other->has_ev_wait;
        f.hazard=true;
        if(f.opposite && f.blocker)return f;
    }
    return f;
}
'''+s[j:]
i=s.index('        bool opposite=has_opposite_flight_locked(')
j=s.index('        // A held CCS',i)
s=s[:i]+'''        TailFacts facts=tail_facts_locked(q,(void*)cb,&snap);
        bool opposite=facts.opposite, heldRender=facts.held;
        bool dependent=heldRender || snap.has_ev_wait || facts.blocker ||
            (opposite && (snap.explicitly_enqueued || facts.hazard));
'''+s[j:]
Path('候选/source/queue-candidate.m').write_text(s)
