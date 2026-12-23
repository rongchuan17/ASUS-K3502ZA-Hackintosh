from pathlib import Path
import difflib
old=next(Path('..').glob('67-*/候选/source/queue-candidate.m')).read_text()
s=old.replace('v4.34','v4.38').replace('V9MTL_V434_FORCE','V9MTL_V438_FORCE')
def one(a,b):
 global s
 assert s.count(a)==1
 s=s.replace(a,b)
one('struct CbTrackNode *next;', 'struct CbTrackNode *next, *bucket_next;')
one('static CbTrackNode      *g_cb_nodes = NULL;', '''static CbTrackNode      *g_cb_nodes = NULL;
// All links, including collision chains, are protected by g_eng_lock.
// Keep the original list in insertion order for dependency and hazard scans.
static CbTrackNode *g_cb_index[256];
static inline unsigned cb_bucket(void *cb) {
    uintptr_t u = (uintptr_t)cb >> 4;
    return (unsigned)(u ^ (u >> 8) ^ (u >> 16)) & 255u;
}''')
one('if (g_cb_free_n < CB_FREELIST_MAX) {','''CbTrackNode **link = &g_cb_index[cb_bucket(n->state.cb)];
    while (*link && *link != n) link = &(*link)->bucket_next;
    if (*link) *link = n->bucket_next;
    n->bucket_next = NULL;
    if (g_cb_free_n < CB_FREELIST_MAX) {''')
one('for (CbTrackNode *n=g_cb_nodes; n; n=n->next)\n        if (n->state.cb==cbp)', '''CbTrackNode **bucket = &g_cb_index[cb_bucket(cbp)];
    for (CbTrackNode *n=*bucket; n; n=n->bucket_next)
        if (n->state.cb==cbp)''')
one('n->next=g_cb_nodes; g_cb_nodes=n;', '''n->next=g_cb_nodes; g_cb_nodes=n;
    n->bucket_next=*bucket; *bucket=n;''')
Path('候选/source/queue-candidate.m').write_text(s)
Path('证据/changes.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True))))
