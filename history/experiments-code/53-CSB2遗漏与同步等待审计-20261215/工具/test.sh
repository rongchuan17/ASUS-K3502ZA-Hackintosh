#!/bin/bash
set -eu
for v in 52 46;do
 path=(../"$v"-*/候选/kernel*/source)
 opt=(-DCSB2)
 if [[ $v == 46 ]];then opt=(-DV3);fi
 for mode in opt san;do
  flags=(-O2)
  if [[ $mode == san ]];then flags=(-O1 -fsanitize=address,undefined -fno-sanitize-recover=all);fi
  echo "archive $v $mode"
  clang++ -std=c++17 "${flags[@]}" "${opt[@]}" -I"${path[0]}" 工具/guards.cpp -o 工具/test$v-$mode
  工具/test$v-$mode
 done
done
