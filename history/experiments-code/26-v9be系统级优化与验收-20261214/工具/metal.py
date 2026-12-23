from pathlib import Path
import difflib,shutil,subprocess as sp,hashlib
o=Path(__file__).resolve().parents[1];dst=o/'候选/metal-v419';dst.mkdir()
orig=next((o.parent/'07-增量诊断').glob('20261214-v9bb-审计19*/userland-v9mtlinitfix-v417'))
lib='libv9mtlinitfix.dylib'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(orig/lib)==sha(Path('/Library/GPUBundles/V9AV1')/lib)=='cb9234403711f18bd500b5bc197cce92537b56bea094332b8586f7bf3131ed88'
shutil.copytree(orig/'source',dst/'source')
q=dst/'source/queue-candidate.m';old=s=q.read_text()
s=s.replace('v4.17 candidate','v4.19 isolated candidate').replace('#define V9MTL_VERSION_STR "v4.17"','#define V9MTL_VERSION_STR "v4.19"').replace('getenv("V9MTL_V417_FORCE") != NULL','getenv("V9MTL_V417_FORCE") != NULL || getenv("V9MTL_V419_FORCE") != NULL')
i=s.index('static bool get_cb_snapshot(');j=s.index('static bool take_cb_snapshot(',i)
helper=s[i:j].replace('get_cb_snapshot(id cb, CbTrackSlot *out)','get_cb_snapshot_if_needed(id cb, CbTrackSlot *out, bool filter, uint8_t target)').replace('if (!s) {','''// Only these two transitions consume the snapshot. Decide under the
    // same lock and retain the complete write set if either drain is needed.
    if (!s || (filter &&
        !(s->engine == ENGINE_RCS && target == ENGINE_CCS && s->has_rcs_write) &&
        !(s->engine == ENGINE_CCS && target == ENGINE_RCS && s->has_ccs_dirty))) {''')
s=s[:i]+helper+'''static bool get_cb_snapshot(id cb, CbTrackSlot *out) {
    return get_cb_snapshot_if_needed(cb,out,false,ENGINE_NONE);
}

'''+s[j:]
i=s.index('static void sync_samecb_engine_transition(');j=s.index('static void drain_ccs_for_present(',i)
s=s[:i]+s[i:j].replace('if (!get_cb_snapshot(cb, &snap)) return;', 'if (!get_cb_snapshot_if_needed(cb, &snap, true, targetEngine)) return;',1)+s[j:]
i=s.index('static void drain_ccs_for_present(')
s=s[:i]+s[i:].replace('if (!get_cb_snapshot(cb, &snap)) return;', 'if (!get_cb_snapshot_if_needed(cb, &snap, true, ENGINE_RCS)) return;',1)
assert s.count('get_cb_snapshot_if_needed(')==4 and 'if (!s || (filter' in s
q.write_text(s)
(dst/'v417-v419.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True),fromfile='v417/source/queue-candidate.m',tofile='v419/source/queue-candidate.m')))
t=next(o.parent.glob('24-v9bc-v9bd*/候选/run_v418_regression.py')).read_text().replace('V418','V419').replace('v418','v419').replace('4.18','4.19').replace('WORK = ROOT.parent','WORK = ROOT.parent.parent')
(dst/'regression.py').write_text(t)
sp.run(['/usr/bin/clang','-O2','-dynamiclib','-fblocks','-fno-objc-arc','-framework','Foundation','-framework','IOSurface','-framework','Metal','-framework','CoreFoundation','-install_name','/Library/GPUBundles/V9AV1/'+lib,q,'-o',dst/lib],check=True)
for args in [['-s','-','--force'],['--verify','--strict']]:sp.run(['/usr/bin/codesign',*args,dst/lib],check=True)
def exports(p):return sorted(sp.check_output(['/usr/bin/nm','-gjU',p],text=True).splitlines())
assert exports(dst/lib)==exports(orig/lib)
print('matched exports',len(exports(dst/lib)),sha(dst/lib))
