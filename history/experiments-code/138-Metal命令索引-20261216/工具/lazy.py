from pathlib import Path
import difflib
p=Path('候选/source/queue-candidate.m')
s=p.read_text()
def one(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
one('static CbTrackNode *g_cb_index[256];','''static CbTrackNode *g_cb_index[256];
static bool g_cb_index_active;''')
one('    CbTrackNode **link = &g_cb_index[cb_bucket(n->state.cb)];','''    if (g_cb_index_active) {
        CbTrackNode **link = &g_cb_index[cb_bucket(n->state.cb)];''')
one('    n->bucket_next = NULL;', '''        n->bucket_next = NULL;
        if (!g_cb_nodes) g_cb_index_active = false;
    }''')
one('''    CbTrackNode **bucket = &g_cb_index[cb_bucket(cbp)];
    for (CbTrackNode *n=*bucket; n; n=n->bucket_next)
        if (n->state.cb==cbp) return &n->state;''','''    if (!g_cb_index_active) {
        unsigned depth = 0;
        for (CbTrackNode *n=g_cb_nodes; n; n=n->next) {
            if (n->state.cb==cbp) return &n->state;
            ++depth;
        }
        if (create && depth >= 32) {
            for (CbTrackNode *n=g_cb_nodes; n; n=n->next) {
                CbTrackNode **head=&g_cb_index[cb_bucket(n->state.cb)];
                n->bucket_next=*head;
                *head=n;
            }
            g_cb_index_active=true;
        }
    } else {
        for (CbTrackNode *n=g_cb_index[cb_bucket(cbp)]; n; n=n->bucket_next)
            if (n->state.cb==cbp) return &n->state;
    }''')
one('    n->bucket_next=*bucket; *bucket=n;', '''    if (g_cb_index_active) {
        CbTrackNode **bucket=&g_cb_index[cb_bucket(cbp)];
        n->bucket_next=*bucket; *bucket=n;
    }''')
s=s.replace('    while (*link && *link != n)', '        while (*link && *link != n)').replace('    if (*link) *link = n->bucket_next;', '        if (*link) *link = n->bucket_next;')
p.write_text(s)
old=next(Path('..').glob('67-*/候选/source/queue-candidate.m')).read_text()
Path('证据/changes.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True))))
