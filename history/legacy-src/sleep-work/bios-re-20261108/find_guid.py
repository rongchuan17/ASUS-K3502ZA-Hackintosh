#!/usr/bin/env python3
"""find_guid.py — 在所有 FV 和原始镜像里搜索协议 GUID 6AFD2B77-98C1-4ACD-A6F9-8A9439DE0FB1。"""
import glob, sys

# 6AFD2B77-98C1-4ACD-A6F9-8A9439DE0FB1 的存储字节（Data1/2/3 小端，Data4 原序）
GUID = bytes.fromhex('772bfd6ac198cd4aa6f98a9439de0fb1')

files = ['K3502ZAAS.312'] + sorted(glob.glob('pfat-*.bin'))
for fn in files:
    try:
        data = open(fn, 'rb').read()
    except FileNotFoundError:
        continue
    hits = []
    idx = 0
    while True:
        i = data.find(GUID, idx)
        if i < 0:
            break
        hits.append(i)
        idx = i + 1
    if hits:
        print(f"{fn} (0x{len(data):X} B): {len(hits)} 处")
        for h in hits:
            ctx = data[h-0x18:h+0x20].hex(' ')
            print(f"   0x{h:07X}  {ctx}")
