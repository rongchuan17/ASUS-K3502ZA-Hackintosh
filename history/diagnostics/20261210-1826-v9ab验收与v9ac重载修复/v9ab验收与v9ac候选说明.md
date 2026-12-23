# v9ab 重启验收、LookupPatchPlus 重载缺陷定位与 v9ac 候选构建

记录时间：2026-12-10 18:28+08:00。

## 1. v9ab 重启验收结果（未通过：CSB 仍为 state=5 / fw-balance=0）

- 已正常加载 `v9ab`：UUID `92AB626C-E9EE-35A2-A1BF-77F966CDEAAD`，`asus-bcs-wake-source-build = v9ab-csb-exact-start-lookup`。
- 健康基线全绿：全部 8 项故障计数、`recoveryCount`、原生超时计数均为 `0`，无新增 `.gpuRestart`，`mtl4.7` / `HDR4.4` 哈希与严格签名未变，`xe-ccs-gather-fw-balance = 1`。
- **但 CSB 补丁仍未生效**：`xe-csb-pointer-install-state = 5`、`xe-csb-pointer-fw-balance = 0`。按门禁规则，立即停止追加 GPU 负载并排查真实根因。

## 2. 真实根因：编译期 `LookupPatchPlus` 模板重载陷阱（机器码实证）

在 `kern_gen11.cpp:16719-16725` 中：

```cpp
uint8_t find[ASUSCsbPointerForceWake::PatchBytes], replace[ASUSCsbPointerForceWake::PatchBytes];
...
LookupPatchPlus patch{kext, find, replace, sizeof(find), 1};
```

由于 `find` 与 `replace` 是 `uint8_t[40]` 数组而非 `const uint8_t *`，C++ 重载决议静默匹配了 `kern_patcherplus.hpp:101` 的数组模板构造函数：

```cpp
template<size_t N>
LookupPatchPlus(KextInfo *kext, const UInt8 (&find)[N], const UInt8 (&replace)[N], size_t count, size_t skip = 0);
```

导致编译产物中实际构造的字段变为：
- `size = N = 40 (0x28)`
- **`count = sizeof(find) = 40 (0x28)`**（本应为 `1`）
- **`skip = 1`**（本应为 `0`）

进一步导致 `LookupPatchPlus::apply`（`kern_patcherplus.cpp:75`）因 `this->skip != 0` 根本没有调用 `patcher.applyLookupPatch()`（不会关闭内核写保护 `CR0.WP`），而是走了 `KernelPatcher::findAndReplaceWithMask(..., count=40, skip=1)`，直接跳过唯一匹配点并返回失败（`state=5`）。这与 `kern_gen11.cpp:5948-5950` 此前记录的 `xe/topo5` 陷阱完全同源。

对实机已编译的 `v9ab` 二进制执行 `otool -tV` 的机器码实证：

```asm
000000000000e0e0  movq  $0x28, -0x468(%rbp)  ; size  = 40
000000000000e0eb  movq  $0x28, -0x460(%rbp)  ; count = 40  <-- 缺陷
000000000000e0f6  movq  $0x0,  -0x458(%rbp)  ; findMask = 0
000000000000e101  movq  $0x0,  -0x450(%rbp)  ; replaceMask = 0
000000000000e10c  movq  $0x1,  -0x448(%rbp)  ; skip  = 1   <-- 缺陷
```

## 3. v9ac 独立修订与机器码验证（尚未写入 EFI）

在独立目录 [revision-v9ac](revision-v9ac) 中仅对 `kern_gen11.cpp` 作最小改动（详见 [source.diff](revision-v9ac/source.diff)）：
1. 构建标识更新为 `v9ac-csb-lookup-overload-fix`。
2. 将 `find` / `replace` 显式退化为 `const uint8_t *findPtr = find; const uint8_t *replacePtr = replace;` 再传入 `LookupPatchPlus patch{kext, findPtr, replacePtr, sizeof(find), 1};`，强制绑定非模板构造函数（同时保留 `v9ab` 的 `sizeof(find)+1` 精确起点边界修复与 40 字节 ForceWake 补丁不变）。

编译与验证结果：
- 候选 UUID：`3B7277B2-E291-3DDF-B2EC-5B9EC1477D4E`
- 候选二进制 SHA-256：`144df6fdbb3e065737a6a19c1fa127f85670ba83db0bd8223fa54aac9c4603f6`
- 49 个源码文件编译前/编译时/编译后清单一致，严格签名通过（[result.json](revision-v9ac/candidate-build/result.json)）。
- **编译产物 `otool -tV` 机器码实证**（[machine-code-qualification.json](revision-v9ac/machine-code-qualification.json)）：
  ```asm
  000000000000e0e0  movq  $0x28, -0x468(%rbp)  ; size  = 40
  000000000000e0eb  movq  $0x1,  -0x460(%rbp)  ; count = 1   (已修正)
  000000000000e0f6  movq  $0x0,  -0x458(%rbp)  ; findMask = 0
  000000000000e101  movq  $0x0,  -0x450(%rbp)  ; replaceMask = 0
  000000000000e10c  movq  $0x0,  -0x448(%rbp)  ; skip  = 0   (已修正)
  000000000000e12a  movl  $0x29, %ecx          ; maxSize = 41
  ```
- 部署预检 `deploy_efi.py prepare` 已通过（[prepare-qualification.json](revision-v9ac/deployment/prepare-qualification.json)）：
  - `before_sha256`：`2ee953cc47e1d29d8c3b85cd1fd3203d9a79dbc1e6ef1a1ddf990851d4e6c979`（当前 `v9ab` 实机 EFI）
  - `after_sha256`：`b7750c1420d4cf6c1aefe83804adb2794375170b8ba7a1707d8b85730ec0d224`
  - `boot_args_changed = false`，保持 `mtl4.7` / `HDR4.4` 与全部回退材料不变。

## 4. 下一步

等待用户确认后，通过本机管理员弹窗执行 `v9ab -> v9ac` 事务写入与独立回读（不自动重启），重启后再运行 [verify_loaded.py](revision-v9ac/deployment/verify_loaded.py) 验证 `xe-csb-pointer-install-state = 6` 与 `xe-csb-pointer-fw-balance = 1`。
