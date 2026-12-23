#!/usr/bin/env python3
"""Small native-launcher backend. Never installs, loads or restarts anything."""
from pathlib import Path
import json
import os
import subprocess
import sys

BASE=Path(__file__).resolve().parent
tool=BASE/'release/tools/asusfan'
if len(sys.argv)!=2 or sys.argv[1] not in ('boost','restore','status'):
    raise SystemExit('不支持的操作。')
operation=sys.argv[1]
if os.geteuid()!=0:raise SystemExit('请通过控制应用运行，并在 macOS 系统窗口完成管理员认证。')
args=['boost','300'] if operation=='boost' else [operation]
p=subprocess.run([str(tool),*args],capture_output=True,text=True)
try:s=json.loads(p.stdout)
except Exception:raise SystemExit('未找到已加载的风扇驱动；请从已配置的 UMaster 启动。')
if p.returncode:
    errors={'lease-already-active':'当前已有临时散热任务；请等待结束或先恢复原档位。',
            'profile-read-failed':'暂时无法读取固件档位，未确认切档。',
            'restore-not-confirmed':'尚未确认恢复，请保留当前状态并继续排查。',
            'profile-write-failed':'原厂档位命令失败，请查看详细状态。',
            'profile-readback-mismatch':'未能确认档位切换，请查看详细状态。'}
    raise SystemExit(errors.get(s.get('LastResult'),'操作未成功，请查看详细状态。'))
modes={0:'标准',1:'静音',2:'性能'}
mode=modes.get(s.get('CurrentMode'),'未知')
temperature=s.get('ECReportedCPUTemperatureC')
if s.get('RecoveryRequired'):raise SystemExit('需要检查恢复状态；请先使用“恢复原档位”。')
if operation=='boost':
    if s.get('LastResult')=='already-performance':
        message='当前已经是原厂性能档，本次没有改变设置。'
    else:message='已切换到原厂性能档。累计清醒 5 分钟后恢复原档位；也可随时点击“恢复原档位”。'
elif operation=='restore':
    message='已结束临时散热任务，恢复原档位。' if s.get('LastResult')=='ok' else '当前没有需要恢复的临时散热任务。'
    if s.get('LastResult')=='external-profile-change-preserved':message='档位已被其他控制器改变，已保留其选择并结束本次临时任务。'
else:
    message=f'当前档位：{mode}。'
    if s.get('LeaseActive'):message+=f' 临时增强剩余约 {s.get("RemainingAwakeSeconds",0)} 秒清醒时间。'
    if temperature is not None:message+=f'\n固件报告的 CPU 温度：{temperature}°C。'
    message+='\n实际 RPM 暂不可读。'
print(message)
