from pathlib import Path
import hashlib,shutil,subprocess as sp,tempfile,difflib
def inventory(d):return {str(f.relative_to(d)):hashlib.sha256(f.read_bytes()).hexdigest() for f in d.rglob('*') if f.is_file()}
system=Path('/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib')
old=next(Path('..').glob('44-*'))/'候选/metal-v430'
prev=next(Path('..').glob('46-*'))/'候选/metal-v431'
assert system.read_bytes()==(old/system.name).read_bytes() and hashlib.sha256(system.read_bytes()).hexdigest()=='7ad324a68052e4b9a95c3e530dbdd8e456c26073e1550136f79859a5b5ac7557'
for a,b,label in [(old,Path('日用候选'),'430-4301'),(prev,Path('候选'),'431-432')]:
    before=a/'source';after=b/'source'
    assert inventory(before).keys()==inventory(after).keys()
    lines=[]
    for f in sorted(inventory(after)):
        lines+=list(difflib.unified_diff((before/f).read_text().splitlines(True),(after/f).read_text().splitlines(True),'a/'+f,'b/'+f))
    patch=b/(label+'.diff')
    patch.write_text(''.join(lines))
    with tempfile.TemporaryDirectory() as t:
        d=shutil.copytree(before,Path(t)/'source')
        for flags,expected in [([],after),(['-R'],before)]:
            sp.run(['patch','-p1','-F','0','-s',*flags,'-i',patch.resolve()],cwd=d,check=True)
            assert inventory(d)==inventory(expected)
        dylib=b/system.name
        sp.run(['codesign','--verify','--strict',dylib],check=True)
        assert sorted(sp.check_output(['nm','-gUj',dylib]).splitlines())==sorted(sp.check_output(['nm','-gUj',system]).splitlines())
        print(label,'patch forward and reverse OK, codesign and exports OK',hashlib.sha256(dylib.read_bytes()).hexdigest())
q='source/queue-candidate.m'
assert (old/q).read_text().replace('V9MTL_V430_FORCE','V9MTL_V4301_FORCE').replace('"v4.30"','"v4.30.1"')==Path('日用候选',q).read_text()
print('4.30.1 queue source identical except version string and test flag')
