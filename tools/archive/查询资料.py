#!/usr/bin/env python3
from pathlib import Path
import sqlite3, sys

root=Path(__file__).resolve().parents[1]
if len(sys.argv)<2:
    raise SystemExit('Usage: python3 查询资料.py keyword')
word=' '.join(sys.argv[1:]);pattern='%'+word+'%'
db=sqlite3.connect((root/'05-文件索引/资料检索.sqlite3').as_uri()+'?mode=ro&immutable=1',uri=True)
print('FILES')
for source,archive in db.execute('select source,archive from files where source like ? or archive like ? limit 60',(pattern,pattern)):
    print(archive+'\n  <- '+source)
print('\nDOCUMENT CONTENT')
for path,title in db.execute('select path,title from documents where title like ? or body like ? limit 40',(pattern,pattern)):
    print(path+' | '+title)
