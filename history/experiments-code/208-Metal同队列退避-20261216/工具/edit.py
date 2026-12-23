from pathlib import Path
s=next(Path('..').glob('67-*/候选/source/queue-candidate.m')).read_text()
def edit(old,new):
 global s
 assert s.count(old)==1,old
 s=s.replace(old,new)
edit('"v4.34"','"v4.40"')
edit('v4.29 low-overhead commit & status fast-path candidate','v4.40 same-queue pacing backoff')
edit('        if (wait_more && !counted) g_recent_pace_wait_ns = now;', '''        // Existing waiters must honor the same temporary pacing exemption
        // as new callers. Never allocate/evict a profile for this lookup.
        bool backoff = false, opened = false;
        if (wait_more) {
            for (unsigned i=0; i<MQ_Q_PROFILE_SLOTS; ++i) {
                if (g_q_profiles[i].q != q) continue;
                backoff = g_q_profiles[i].backoff_until_ns > now;
                break;
            }
        }
        if (backoff) {
            // Do not clear the shared deadline, synthesize completion or
            // touch the separate dependency ticket/condition path.
            os_unfair_lock_unlock(&g_eng_lock);
            __atomic_fetch_add(&g_stat_mq_pace_backoffs,1ull,__ATOMIC_RELAXED);
            if (counted && now >= start_ns) record_mq_wait_max_ns(now - start_ns);
            __atomic_fetch_sub(&st->waiters,1,__ATOMIC_SEQ_CST);
            pthread_mutex_unlock(&st->mtx);
            return;
        }
        if (wait_more && !counted) g_recent_pace_wait_ns = now;''')
edit('                    prof->backoff_until_ns = now + MQ_BACKOFF_NS;', '''                    prof->backoff_until_ns = now + MQ_BACKOFF_NS;
                    opened = true;''')
edit('                prof->backoff_until_ns = 0;', '''                if (now >= prof->backoff_until_ns) prof->backoff_until_ns = 0;''')
edit('        if (wait_more && !counted) {','''        // st->mtx is already held. A colliding queue rechecks its own
        // predicate and original absolute deadline after this broadcast.
        if (opened) pthread_cond_broadcast(&st->cv);
        if (wait_more && !counted) {''')
Path('候选/source/queue-candidate.m').write_text(s)
