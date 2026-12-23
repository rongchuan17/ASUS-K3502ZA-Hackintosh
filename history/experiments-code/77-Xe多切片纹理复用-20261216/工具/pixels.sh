set -eu
cd "$(dirname "$0")/.."
sed -n '/^static void w_gen_mip(/,/^}/p' ../68-*/候选/source/libxedrv_v24.m|sed 's/w_gen_mip/mip_a/' >证据/a.h
sed -n '/^static id<MTLTexture> xe_new_mip_scratch(/,/^}/p; /^static void w_gen_mip(/,/^}/p' 候选/source/libxedrv_v24.m|sed 's/w_gen_mip/mip_b/' >证据/b.h
clang -O2 -Werror -fblocks -fno-objc-arc -framework Metal -framework Foundation -I证据 工具/pixels.m -o 证据/pixels
