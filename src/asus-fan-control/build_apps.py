#!/usr/bin/env python3
from pathlib import Path
import subprocess

BASE=Path(__file__).resolve().parent
OUT=BASE/'release/apps'
OUT.mkdir(exist_ok=True)
SOURCE=BASE/'launcher-source';SOURCE.mkdir(exist_ok=True)

def literal(s):return '"'+s.replace('\\','\\\\').replace('"','\\"')+'"'

for title,operation in [('增强散热5分钟','boost'),('恢复原档位','restore'),('查看散热状态','status')]:
    source=SOURCE/(title+'.applescript')
    source.write_text(f'''try
    set messageText to do shell script (quoted form of "/usr/bin/python3" & " " & quoted form of {literal(str(BASE/'desktop_control.py'))} & " " & {literal(operation)}) with administrator privileges
    display dialog messageText with title "风扇控制" buttons {{"好"}} default button "好"
on error messageText number errorNumber
    if errorNumber is not -128 then
        display dialog ("操作未完成：" & messageText) with title "风扇控制" buttons {{"好"}} default button "好"
    end if
end try
''')
    app=OUT/(title+'.app')
    if app.exists():raise RuntimeError('Launcher already exists; review before replacing it.')
    subprocess.run(['/usr/bin/osacompile','-o',str(app),str(source)],check=True,capture_output=True)
    subprocess.run(['/usr/bin/codesign','--force','--sign','-',str(app)],check=True,capture_output=True)
    subprocess.run(['/usr/bin/codesign','--verify','--strict','--verbose=2',str(app)],check=True,capture_output=True)
    print(app)
