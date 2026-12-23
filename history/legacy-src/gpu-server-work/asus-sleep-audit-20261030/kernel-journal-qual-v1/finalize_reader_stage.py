# -*- coding: utf-8 -*-
"""Close the single-use qualification using the actual user route confirmation. Local files only."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import json

root = Path(__file__).resolve().parent
q = Path((root/'latest-qualification.txt').read_text().strip())
out = q/'read-stage'
r = json.loads((out/'result.json').read_text())
runtime = json.loads((out/'runtime-after-reader.json').read_text())
now = datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
if not (r['all_4096_bytes_match'] and r['baseline_runtime_restored'] and runtime['writer_not_loaded']):
    raise ValueError('cannot finalize failed qualification')
confirmation = {'captured_local':now, 'user_reply':'路线正确，功能正常',
                'confirmation_prompt':'手动普通重启后直接进入 UEFI 运行新读取器，未先启动其他系统；返回当前 macOS 后日常功能仍正常',
                'observed_boot_uuid':runtime['boot_uuid']}
(out/'user-confirmation.json').write_text(json.dumps(confirmation, ensure_ascii=False, indent=2)+'\n')
r.update({'user_confirmation':'路线正确，功能正常', 'normal_restart_route_confirmed':True,
          'user_daily_functions_confirmed':True, 'normal_restart_retention_verified':True,
          'kernel_write_retention_verified':True, 'case_closed_single_use':True,
          'scope':'One kernel-owned wired page was written and flushed by the approved startup writer, then fully read back after one user-confirmed ordinary manual restart directly to the guarded UEFI reader. Baseline runtime restored. No failure-reset retention, late-context mapping or sleep/wake success established.'})
(out/'result.json').write_text(json.dumps(r, ensure_ascii=False, indent=2)+'\n')
report = f'''# 内核自有页普通重启留存：一次通过

2026-11-01，Asia/Shanghai。用户确认“路线正确，功能正常”：手动普通重启直接进入 UEFI 新读取器，没有其他系统介入，返回 macOS 后功能正常。

64-byte 描述与首次内核启动预检完全一致；4264-byte 原始读取报告的 CRC/提交字有效，报告嵌入描述同样一致。地址 {r['physical_address']} 的 4096 字节与本 case 已知模式全部相同。读取器先验证当前空闲地图，再认领、复核、读出并释放；flags=15，地图、分配、释放和 gate 状态均为0。

写入启动 UUID：{r['writer_macos_boot_uuid']}。读取后当前观察到的启动 UUID：{r['post_reader_observed_boot_uuid']}。两者不同；FAT 时间不用于推断事件顺序。

原基线配置 SHA256、实际启动参数、原 NootedGreen UUID 和六项修复标记一致；本轮 writer 模块及服务均不存在。原 EFI 的290个文件内容保持基线，新增3个 kext 文件作为未启用副本保留。未执行代理电源操作。

描述 SHA256：{r['descriptor_sha256']}。读取报告 SHA256：{r['report_sha256']}。原始文件已在本目录归档，也继续保留在 UMaster；本 case 关闭，不重复运行。

结论只限这页在这条普通重启路线的留存。不证明故障复位留存、不证明 IdlePML4 切换后的代码/数据/栈可达，也不证明睡眠成功。下一步仅在工作目录审计原生边界与页表约束，再准备真实阶段日志的完整候选。没有新增睡眠授权。
'''
(out/'结论.md').write_text(report)
p = root.parent/'current-status.json'
s = json.loads(p.read_text())
(out/'status-before.json').write_text(json.dumps(s, ensure_ascii=False, indent=2)+'\n')
s.update({'updated_local':now, 'updated_client_date':'2026-11-01', 'boot_session':runtime['boot_uuid'],
          'latest_observed_boot_session':runtime['boot_uuid'],
          'current_runtime_observation':str(out/'runtime-after-reader.json'),
          'state':'Kernel-owned page normal-restart retention qualification passed once; original baseline runtime restored. Offline low-level mapping and stage probe boundary audit continues. No sleep authorization.',
          'next':'Audit exact IdlePML4 relationships and safe phase boundaries in isolation, then prepare reviewable stage-journal candidate before proposing any further hardware test.',
          'sleep_authorized':False, 'sleep_test_authorized':False, 'pending_normal_boot_qualification':False})
s['kernel_journal_qual_v1'].update({'phase':'complete_kernel_write_normal_restart_qualification',
    'ordinary_restarts_observed':2, 'hardware_qualified':True, 'qualification_scope':r['scope'],
    'normal_restart_retention_verified':True, 'kernel_write_retention_verified':True,
    'failure_reset_retention_verified':False, 'low_level_mapping_qualified':False,
    'case_closed_single_use':True, 'writer_currently_running_until_reset':False,
    'writer_not_loaded':True, 'disk_config_restored_to_baseline':True, 'baseline_runtime_restored':True,
    'user_daily_functions_confirmed':True, 'result':str(out/'result.json'),
    'post_reader_observed_boot_uuid':runtime['boot_uuid']})
p.write_text(json.dumps(s, ensure_ascii=False, indent=2)+'\n')
print(json.dumps({'qualification_closed':True, 'result':str(out/'result.json'),
                  'report_sha256':r['report_sha256'], 'current_boot':runtime['boot_uuid']}))
