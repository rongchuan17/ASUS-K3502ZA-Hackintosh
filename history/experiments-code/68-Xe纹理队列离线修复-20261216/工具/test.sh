#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
for v in 0 1; do
 src=候选/source
 if [ "$v" = 0 ];then src=$(echo ../07*/20261213-v9av*/userland-libxedrv-v24/source);fi
 sed 's/__attribute__((constructor)) static void xedrv17_init/static void xedrv17_init/' "$src"/libxedrv_v24.m >证据/mock$v.m
 printf '\n' >>证据/mock$v.m
 cat 工具/mock.m >>证据/mock$v.m
 for opts in "-O2" "-O1 -fsanitize=address,undefined -fno-sanitize-recover=all";do
  clang $opts -DFIX=$v -I"$src" -fblocks -fno-objc-arc -framework Foundation -framework Metal -framework IOSurface -framework CoreFoundation 证据/mock$v.m -o 证据/mock$v
  证据/mock$v
 done
done
