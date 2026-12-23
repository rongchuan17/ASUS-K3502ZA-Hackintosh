#!/bin/bash
set -eu
cd "$(dirname "$0")"/../候选
lib=libv9mtlinitfix.dylib
orig=../../07-增量诊断/20261214-v9bb-审计19全栈系统性修复/userland-v9mtlinitfix-v417
diff -u "$orig/source/queue-candidate.m" source/queue-candidate.m > v417-v418.diff || test $? = 1
clang -O2 -dynamiclib -fblocks -fno-objc-arc -framework Foundation -framework IOSurface -framework Metal -framework CoreFoundation -install_name /Library/GPUBundles/V9AV1/$lib source/queue-candidate.m -o "$lib"
codesign -s - --force "$lib"
codesign --verify --strict "$lib"
nm -gjU "$orig/$lib" | sort > ../证据/v417.exports
nm -gjU "$lib" | sort > ../证据/v418.exports
diff ../证据/v417.exports ../证据/v418.exports
shasum -a 256 "$lib" "$orig/$lib" /Library/GPUBundles/V9AV1/$lib
