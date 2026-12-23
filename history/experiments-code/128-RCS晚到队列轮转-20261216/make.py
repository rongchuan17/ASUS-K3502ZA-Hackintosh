from pathlib import Path
s=Path('original.hpp').read_text()
a='if (nextCur < 0) nextCur = bit;\n                        if (samples && nextCur==bit) ++samples->peerVacant;'
b='''if (nextCur < 0) {
                            if (samples) ++samples->peerVacant;
                            nextCur = bit;
                            // Only rotate if the original snapshot still contains work.
                            const uint64_t depth = (tail - firstIdx) & kChanRingMask;
                            if (depth > 1u && armedBit4) {
                                const uint64_t headNow = *reinterpret_cast<const uint64_t *>(ch + kChanHeadOff) & kChanRingMask;
                                const uint64_t consumed = (headNow - firstIdx) & kChanRingMask;
                                if (consumed && consumed < depth)
                                    nextCur = nextCursorAfter(peerHidden, pick);
                            }
                        }'''
assert s.count(a)==1
Path('ASUSRcsPriSched.hpp').write_text(s.replace(a,b))
s=Path('ASUSRcsPriSched.hpp').read_text()
s=s.replace('if (armedBit4) {','bool remains = false;\n            if (armedBit4) {').replace('if (samples && !used)', 'remains = used && advanced < ((tail - origHead) & kChanRingMask);\n                if (samples && !used)')
l=s.index('const uint64_t depth =');r=s.index('\n                        }',l)
s=s[:l]+'if (remains) nextCur = nextCursorAfter(peerHidden, pick);'+s[r:]
Path('ASUSRcsPriSched.hpp').write_text(s)
Path('old.hpp').write_text(Path('original.hpp').read_text().replace('namespace ASUSRcsPriSched','namespace Original'))
