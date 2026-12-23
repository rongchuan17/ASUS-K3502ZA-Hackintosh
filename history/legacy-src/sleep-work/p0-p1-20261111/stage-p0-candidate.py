#!/usr/bin/env python3
"""P0.2 staging: build candidate config.plist + structured diff from the
actual booted ESP config (disk4s4 USB "OC", verified 2026-11-11).

Writes only into work/p0-p1-20261111/staging/. No EFI/pmset/NVRAM writes.
"""
import hashlib
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

WORK = Path('/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题/work/p0-p1-20261111')
STAGE = WORK / 'staging'
STAGE.mkdir(exist_ok=True)

SRC = Path('/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题/work/audit-20261107/baseline-restore-20261110-025631/config.plist.before')
KEXT_BASE = Path('/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题/work/ec-sleep-skip-20261106/install-20261106-211438/NootedGreen.kext.before')

REMOVE_ARGS = {'-ngreennvshash', '-ngreenwakemark'}
EC_ID = 'com.apple.driver.AppleACPIEC'

p = plistlib.loads(SRC.read_bytes())
boot_guid = None
for g, d in p.get('NVRAM', {}).get('Add', {}).items():
    if isinstance(d, dict) and d.get('boot-args'):
        boot_guid = g
        break
assert boot_guid

orig_args = p['NVRAM']['Add'][boot_guid]['boot-args'].split()
new_args = [a for a in orig_args if a not in REMOVE_ARGS]
removed_args = [a for a in orig_args if a in REMOVE_ARGS]

patches = p['Kernel']['Patch']
kept, dropped = [], []
for x in patches:
    (dropped if x.get('Identifier') == EC_ID else kept).append(x)
p['Kernel']['Patch'] = kept
p['NVRAM']['Add'][boot_guid]['boot-args'] = ' '.join(new_args)

cand = STAGE / 'config.candidate.plist'
cand.write_bytes(plistlib.dumps(p))

# --- outputs ---
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

src_sha = sha(SRC)
cand_sha = sha(cand)
lint = subprocess.run(['plutil', '-lint', str(cand)], capture_output=True, text=True)
kext_bin = KEXT_BASE / 'Contents/MacOS/NootedGreen'
kext_sha = sha(kext_bin)
uuid = subprocess.run(['dwarfdump', '--uuid', str(kext_bin)], capture_output=True, text=True).stdout.strip()
sign = subprocess.run(['codesign', '--verify', '--strict', str(KEXT_BASE)], capture_output=True, text=True)

lines = []
W = lines.append
W('# P0.2 候选差异(实际引导 plist)')
W('# 输入:实际引导 ESP = disk4s4(USB, 卷标 OC, GPT UUID 44850DE5-5A93-43B2-AAC9-C455AF6047E4) 的 /EFI/OC/config.plist')
W('# 核对:盘上 plist SHA-256 = 4b1af9b8… 与工作区回执(baseline-restore-20261110-025631/config.plist.before)字节级一致;')
W('#      盘上 NootedGreen = 3180915c…(基线 2CF51524),与运行中加载 UUID 一致;二进制 mtime 2026-11-10 02:56:32(02:56 回退脚本只写到 kext、未动 plist)。')
W(f'# 输入 plist SHA-256: {src_sha}')
W(f'# 候选 plist SHA-256: {cand_sha}   plutil -lint: {"OK" if lint.returncode==0 else lint.stderr}')
W(f'# 基线 kext: UUID 期望 2CF51524-B4B7-36F2-87D3-7B5E99C7AD75  实际: {uuid}')
W(f'# 基线 kext SHA-256: {kext_sha}   codesign --strict: {"通过" if sign.returncode==0 else "失败: "+sign.stderr}')
W('')
W('## boot-args 逐 token 差异')
W(f'移除 {len(removed_args)} 个诊断 token: {", ".join(removed_args) or "(无)"}')
W(f'保留 {len(new_args)} 个 token。')
W('')
W('保留 token 分类(本轮不删,仅记录):')
categories = {
    'NootedGreen 调优(历史基线)': ['-ngreenasusdiag', '-ngreenasuspanel', '-ngreentglwithgfx', '-allow3d', '-disablegfxfirmware',
                     'ngreen-dmc=adlp', '-ngreenv189', '-ngreenkeepefi', '-ngreenxefix', '-ngreenfixbootmode',
                     'ngreenSched=4', 'ngreenV142=3', 'ngreen-eu=80', 'ngreen-l3=6', '-ngreennoblr', 'alcid=28',
                     '-ngreenasusauxbl', '-ngreenasusnvramfix', '-ngreenasuscursorarb', '-ngreenasuscursordiag',
                     '-ngreenasuslinearcursor', '-ngreenasusd13tc', '-ngreenasusbcslegacy', '-ngreenasusuitrace',
                     '-ngreenasusfbtdivguard'],
    '通用/调试': ['-v', 'debug=0x100', 'keepsyms=1', 'ctrsmt=full', 'swd_panic=1', 'amfi_get_out_of_my_way=1'],
    '探针类(历史,是否进日用档单独决策)': ['-asusresetprobe', '-asuswakearmcmos', '-asuswakearmawake'],
    'RTC': ['rtc=2'],
    '其他': [],
}
used = set()
for cat, toks in categories.items():
    hits = [t for t in new_args if t in toks]
    used.update(hits)
    W(f'- {cat}: {", ".join(hits) or "(无)"}')
W(f'- 未分类: {", ".join(t for t in new_args if t not in used) or "(无)"}')
W('')
W('## Kernel/Patch 差异')
W(f'移除 {len(dropped)} 条 {EC_ID}(EC probe 实验补丁):')
for x in dropped:
    W(f'  - {x.get("Comment")}: Find={ (x.get("Find") or b"").hex() } Replace={ (x.get("Replace") or b"").hex() }')
W(f'保留 {len(kept)} 条:')
for x in kept:
    W(f'  - {x.get("Comment")} | {x.get("Identifier")} | Enabled={x.get("Enabled")}')
W('')
W('## ACPI / 引导项 / kext 清单(保留不动)')
W(f'ACPI/Add {len(p["ACPI"]["Add"])} 项(SSDT-EC-PRW Enabled=False 保持), Delete={p["ACPI"].get("Delete")}')
W(f'BlessOverride={p["Misc"].get("BlessOverride")}')
W(f'Kernel/Add {len(p["Kernel"]["Add"])} 项(含 NootedGreen/ASUSResetProbe/AsusK35FanControl)')

(WORK / 'config.diff').write_text('\n'.join(lines) + '\n')

manifest = [
    'candidate-manifest',
    f'staging/config.candidate.plist  SHA-256 {cand_sha}',
    f'输入 plist(实际引导)           SHA-256 {src_sha}',
    '实际引导 ESP: disk4s4(USB, 卷标 OC, GPT UUID 44850DE5-5A93-43B2-AAC9-C455AF6047E4)',
    '  注意: 该 U 盘设备号跨启动会变(11-10 曾为 disk2s4),写入前用卷标 OC + GPT UUID 重新确认。',
    f'基线 kext bundle 来源: {KEXT_BASE}',
    f'  主可执行文件 SHA-256 {kext_sha}',
    f'  UUID {uuid}',
    f'  codesign --verify --strict: {"通过" if sign.returncode==0 else "失败"}',
    '',
    '回退计划(rollback-plan)',
    '1. 目标 ESP 的写入尚未发生;候选只存在于 staging/。',
    '2. 盘上现状: config.plist=实验态(4b1af9b8)、NootedGreen=基线(3180915c,02:56 写入)、',
    '   plist 历史备份链在 /Volumes/OC/EFI/OC/config.plist.bak-*、kext 备份链在 Kexts/NootedGreen.kext.bak-*。',
    '3. 回退材料(本地):',
    f'   - plist: {SRC}(= 实际引导 plist)',
    '   - kext 实验版 BB5A8434: baseline-restore-20261110-025631/NootedGreen.before',
    f'   - kext 基线 2CF51524: {KEXT_BASE}',
    '4. 写入后校验:plist SHA 与候选一致、kext UUID/SHA 命中、codesign 通过、一次普通重启后逐项验收。',
    '5. pmset 不写入(用户决定沿用诊断档,见 P0-验收单)。',
    '6. 内部 disk0s9 有 10-30 旧版 OC(plist 32664815、kext FDC78ED0),仅作丢失 U 盘时的旧回退,不用于恢复目标。',
]
(WORK / 'candidate-manifest').write_text('\n'.join(manifest) + '\n')

print(f'候选 plist: {cand}')
print(f'config.diff / candidate-manifest 已写入 {WORK}')
print(f'移除 boot-args: {removed_args}')
print(f'移除补丁: {len(dropped)} 条, 保留: {len(kept)} 条')
print(f'lint: {"OK" if lint.returncode==0 else lint.stderr}')
print(f'kext uuid: {uuid}  sign: {"通过" if sign.returncode==0 else "失败"}')
