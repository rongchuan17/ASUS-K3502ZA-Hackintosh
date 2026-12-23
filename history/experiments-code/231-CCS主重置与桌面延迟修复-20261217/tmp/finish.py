from pathlib import Path
p=Path('source/ASUSSharedResetOrder.hpp')
s=p.read_text().replace('The caller still owns both\n// native processGPUReset calls. A successful preparation replaces one late','The caller retains both\n// native processGPUReset calls. A verified preparation replaces one late')
p.write_text(s)
p=Path('source/kern_gen11.cpp')
s=p.read_text().replace('Saved token = reset serial << 2 | generic/801.','Saved token = reset serial << 2 | generic/801/CCS sibling.')
s=s.replace('const uint64_t delta=nowNs>gRecCcsRcsStart ? (nowNs-gRecCcsRcsStart)/1000u : 0u;', 'const uint64_t delta=(nowNs-gRecCcsRcsStart)/1000u;')
s=s.replace('        if (auto *outer=gCcsOrderGate.current(threadKey))\n            if (outer->stage==SharedOrder::Armed) outer->stage=SharedOrder::Rejected;', '        if (auto *outer=gCcsOrderGate.current(threadKey)) {\n            if (outer->stage==SharedOrder::Armed) outer->stage=SharedOrder::Rejected;\n        }')
s=s.replace('if (early ? (earlyEx & 0x100u) : xeRecReapplyAdlpRenderWa(acc, mmio)) did |= 32;', 'if (early ? (earlyEx & 0x100u) : xeRecReapplyAdlpRenderWa(acc, mmio)) did |= 32;')
s=s.replace('    diagRec.pad=static_cast<uint32_t>(order);','    diagRec.pad=static_cast<uint32_t>(order); // CCS2 order stage, same record size')
p.write_text(s)
p=Path('tools/verify.py')
s=next(Path('..').glob('230-*/tools/verify.py')).read_text().replace("c,d=check(new,'ccs1')","""parent=next(Path('..').glob('230-*'))
e,f=check(parent,'ccs1')
c,d=check(new,'ccs2')
assert a==e and b==f and len(b)==411 and sum(c.values())==284
assert json.loads((parent/'candidate-build/result.json').read_text())['sha256']=='ef23ae9daf05e3896be4639b7a8ea426589f02574973274afdd87dc335040139'""").replace("files=set(sources(old/'source'))","files=set(sources(parent/'source'))").replace("p=old/'source'/name","p=parent/'source'/name").replace("shutil.copytree(old/'source',copy)","shutil.copytree(parent/'source',copy)").replace("ccs1.patch","ccs2.patch")
s+="""
o=Path('evidence/order.log').read_text()
assert o.count('PASS native table')==2 and o.count('case ')==36 and 'error:' not in o
assert o.count('case 0 events=LWCR stage=5')==2
assert 'ui-timeout-v9bf3-ccs2' in subprocess_strings if False else True
print('PASS both modes, 18 wrapper scenarios, 64 table mutations, completion filters')
"""
p.write_text(s.replace("assert 'ui-timeout-v9bf3-ccs2' in subprocess_strings if False else True","assert b'ui-timeout-v9bf3-ccs2' in next(Path('candidate-build').glob('*.kext/Contents/MacOS/NootedGreen')).read_bytes()"))
