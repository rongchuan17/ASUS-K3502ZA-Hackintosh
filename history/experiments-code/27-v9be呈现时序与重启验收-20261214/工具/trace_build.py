"""Preserve native probe unchanged. Emit the already captured display-link, render, and completion times after drain."""
from pathlib import Path
import hashlib,subprocess as sp,difflib
h=Path(__file__).resolve().parent
p=next((h.parents[1]/'07-增量诊断').glob('20261214-v9ba-审计18*/cadence-v7/cadence_probe_v7.m'))
old=s=p.read_text()
def sub(x,y):
 global s
 assert s.count(x)==1
 s=s.replace(x,y)
sub('static FrameRow g_rows[16384];','static FrameRow g_rows[16384];\nstatic int skipped[16384];')
sub('skippedInflight++;','skipped[i] = 1; skippedInflight++;')
sub('droppedNoDrawable++;','skipped[i] = 2; droppedNoDrawable++;')
sub('FILE *csv = csvPath ? fopen(csvPath, "w") : NULL;',r'''if (csvPath && mode == 12) {
            char tickfile[4096];
            if (snprintf(tickfile,sizeof(tickfile),"%s.ticks",csvPath) >= (int)sizeof(tickfile)) return 81;
            FILE *details = fopen(tickfile,"wx");
            if (!details) return 82;
            fprintf(details,"seq,tick,target,start,drawable,commit,gpu0,gpu1,completed,requested,shown,callback,submitted,skip,status\n");
            for (int n=0;n<totalTicks;++n) {
                const FrameRow *m=&g_rows[n];
                fprintf(details,"%d,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%.9f,%d,%d,%d\n",
                  n,m->tick,m->target,m->start,m->drawable,m->commit,m->gpu0,m->gpu1,
                  m->completed,m->finalPresentAt,m->shown,m->callback,m->submitted,skipped[n],m->status);
            }
            if (fclose(details)) return 83;
        }
        FILE *csv = csvPath ? fopen(csvPath, "w") : NULL;''')
v=h/'trace.m';v.write_text(s)
(h/'trace.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True),fromfile=p.name,tofile=v.name)))
sp.run(['/usr/bin/clang','-O2','-fobjc-arc','-fblocks',v,'-o',h/'trace',*[a for n in ['AppKit','CoreVideo','Metal','QuartzCore','CoreGraphics','Foundation'] for a in ('-framework',n)]],check=True)
for x in [p,p.with_suffix(''),v,h/'trace']:print(hashlib.sha256(x.read_bytes()).hexdigest(),x.name)
