#!/bin/sh
set -eu
umask 077
tool=$(cd "$(dirname "$0")" && pwd)
dest=$(mktemp -d "$PWD/cross-$(date +%Y%m%d-%H%M%S)-XXXXXX")
cd "$dest"
date > time.txt
"$tool/collect"
date >> time.txt
shasum -a 256 ./*.bin time.txt > SHA256SUMS.txt
printf '%s\n' "$dest"
