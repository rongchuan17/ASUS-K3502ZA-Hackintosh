#!/usr/bin/env python3
from pathlib import Path
import hashlib, json, sys

root=Path(__file__).resolve().parents[1]
all_files='--all' in sys.argv
current=root/'01-当前已验证基线'
def entries():
    current_manifest=current/'全量SHA256SUMS.txt'
    if not all_files and current_manifest.is_file():
        for line in current_manifest.read_text().splitlines():
            digest, name = line.split('  ', 1)
            yield {'kind':'file','path':str(Path(current.name)/name),'sha256':digest}
        return
    with (root/'05-文件索引/归档完整性清单.jsonl').open() as source:
        for line in source:
            item=json.loads(line)
            if all_files or item['path'].startswith(current.name+'/'):
                yield item

bad=[];count=0
for item in entries():
    path=root/item['path'];count+=1
    try:
        if item['kind']=='symlink':
            import os
            okay=path.is_symlink() and os.readlink(path)==item['target']
        else:
            h=hashlib.sha256()
            with path.open('rb') as handle:
                for data in iter(lambda:handle.read(1024*1024),b''):h.update(data)
            okay=h.hexdigest()==item['sha256']
        if not okay:bad.append(item['path'])
    except Exception as error:bad.append(item['path']+': '+str(error))
print(json.dumps({'scope':'all' if all_files else 'current baseline','checked':count,'failed':bad},ensure_ascii=False,indent=2))
raise SystemExit(1 if bad else 0)
