#!/usr/bin/python3
"""只读导出本次启动的BCS记录；不会修改EFI或请求电源操作。"""
import datetime
import json
from pathlib import Path
import plistlib
import shutil
import struct
import subprocess
import zipfile

NAMES = {1:'记录启用',10:'加速器启动入口',11:'原生加速器启动前',12:'原生加速器启动返回',
         13:'加速器启动完成标记',20:'图形引擎启动入口',21:'原生图形引擎启动返回',
         30:'BCS写入完成标记',31:'BCS提交前',32:'BCS提交返回',40:'BCS原生重置入口',
         41:'BCS原生重置返回',50:'重置路由与签名结果',51:'实际调度器字段',52:'环缓冲路由结果',60:'运行列表保护检查',61:'运行列表读回记录',62:'原生签名验证未通过，修正跳过'}

def decode(data):
    if len(data)<32:
        raise ValueError('记录头部不完整')
    magic,version,capacity,count,size,*_=struct.unpack_from('<8I',data)
    if magic!=0x31534342 or version!=1 or size!=40 or capacity not in (64,256) or len(data)!=32+capacity*40:
        raise ValueError('记录格式或长度不符')
    rows=[]
    for i in range(min(count,capacity)):
        begin,event,ns,kind,index,tail,value,end,reserved=struct.unpack_from('<IIQ6I',data,32+i*40)
        if begin!=i+1 or end!=begin:
            continue # IOReg读取瞬间可能存在尚未提交完的条目。
        rows.append({'序号':begin,'事件':NAMES.get(event,str(event)),'事件码':event,
                     '开机秒':ns/1e9,'类型':kind,'索引':index,'队列尾':hex(tail),'值':value})
    return {'格式版本':version,'容量':capacity,'已预约数量':count,'有效记录':rows}

def run(argv):
    try:
        r=subprocess.run(argv,capture_output=True,timeout=20)
        return r.stdout+r.stderr
    except Exception as e:
        return repr(e).encode()

def main():
    dest=Path.home()/'Downloads'/('ASUS-BCS-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
    dest.mkdir(parents=True)
    print('正在只读采集本次启动记录，请稍候……')
    raw=subprocess.check_output(['/usr/sbin/ioreg','-a','-l','-d','1','-p','IOService'])
    (dest/'ioreg-root.plist').write_bytes(raw)
    tree=plistlib.loads(raw)
    root=tree[0] if isinstance(tree,list) else tree
    result={'诊断版本':root.get('asus-bcs-build','未发现诊断标记'),'运行列表修正属性':{k:v for k,v in root.items() if k.startswith('asus-bcs-runlist-')},'记录':{}}
    for key in ('asus-bcs-lifecycle-v1','asus-bcs-ring-v1'):
        if key in root:
            (dest/(key+'.bin')).write_bytes(root[key])
            result['记录'][key]=decode(root[key])
    (dest/'启动时间线.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    for name,argv in [('system.txt',['/usr/sbin/sysctl','kern.bootsessionuuid','kern.boottime','kern.bootargs']),
                      ('loaded-kexts.txt',['/usr/bin/kmutil','showloaded','--list-only']),
                      ('accelerator.plist',['/usr/sbin/ioreg','-a','-l','-r','-c','IntelAccelerator']),
                      ('dmesg.txt',['/sbin/dmesg'])]:
        (dest/name).write_bytes(run(argv))
    reports=Path('/Library/Logs/DiagnosticReports')
    for p in sorted(reports.glob('*.gpuRestart'),key=lambda p:p.stat().st_mtime,reverse=True)[:3]:
        try:shutil.copyfile(p,dest/p.name)
        except OSError as e:(dest/'报告读取限制.txt').write_text(str(e))
    z=dest.with_suffix('.zip')
    with zipfile.ZipFile(z,'w',zipfile.ZIP_DEFLATED) as archive:
        for p in dest.iterdir():
            if p.is_file():archive.write(p,dest.name+'/'+p.name)
    print('采集完成：'+str(z))
    if not result['记录']:
        print('本次启动没有发现BCS诊断记录；不能据此判断故障阶段。')
    print('请将压缩包发回对话。采集未修改系统配置，也未触发睡眠或重启。')

if __name__=='__main__':
    main()
