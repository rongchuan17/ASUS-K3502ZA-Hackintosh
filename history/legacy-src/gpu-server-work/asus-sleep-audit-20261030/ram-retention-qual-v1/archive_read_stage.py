"""Archive the completed UEFI qualification; never accesses physical memory."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
from decode_result import REPORT, decode

root = Path(__file__).resolve().parent
case = json.loads((root / "case.json").read_text())
qualification = Path((root / "latest-qualification.txt").read_text().strip())
seed_result = json.loads((qualification / "seed-stage/result.json").read_text())
post_read_runtime = json.loads((root / "checks/baseline.json").read_text())
current_identity = json.loads((root / "checks/boot-identity-crosscheck.json").read_text())
volume = Path("/Volumes/OC")
seed = (volume / case["seed_file"]).read_bytes()
read = (volume / case["read_file"]).read_bytes()
if seed != (qualification / "seed-stage" / case["seed_file"]).read_bytes():
    raise SystemExit("seed descriptor changed")
if REPORT.unpack(read)[4] != seed:
    raise SystemExit("reader used a different descriptor")
decoded = decode(read, case["case_uuid"])
if decoded["outcome"] != "readback_match" or decoded["flags"] != 15:
    raise SystemExit("qualification did not match")
if post_read_runtime["boot_uuid"] == seed_result["seed_macos_boot_uuid"]:
    raise SystemExit("post-read runtime was not a new boot")
if not (post_read_runtime["backup_matches"] and post_read_runtime["source_unchanged"] and post_read_runtime["repair_markers_match"]):
    raise SystemExit("post-read baseline mismatch")
out = qualification / "read-stage"
out.mkdir()
for name, data in ((case["seed_file"], seed), (case["read_file"], read)):
    (out / name).write_bytes(data)
(out / "decoded.json").write_text(json.dumps(decoded, ensure_ascii=False, indent=2) + "\n")
(out / "runtime-after-reader.json").write_text(json.dumps(post_read_runtime, ensure_ascii=False, indent=2) + "\n")
(out / "current-followup-identity.json").write_text(json.dumps(current_identity, indent=2) + "\n")
result = {"captured_local": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
          "case_uuid": case["case_uuid"], "seed_macos_boot_uuid": seed_result["seed_macos_boot_uuid"],
          "post_reader_macos_boot_uuid": post_read_runtime["boot_uuid"],
          "current_followup_boot_uuid": current_identity["kernel_boot_uuid"],
          "intervening_boot_after_post_reader_collection": current_identity["kernel_boot_uuid"] != post_read_runtime["boot_uuid"],
          "user_confirmation": "路线正确，功能正常",
          "normal_restart_route_confirmed": True, "normal_restart_retention_verified": True,
          "map_claim_release_success": True, "all_4096_bytes_match": True,
          "seed_sha256": hashlib.sha256(seed).hexdigest(), "read_sha256": hashlib.sha256(read).hexdigest(),
          "physical_address": decoded["address"], "fat_timestamps_used_for_event_order": False,
          "failure_reset_retention_verified": False, "kernel_write_retention_verified": False,
          "sleep_success": False, "case_closed_single_use": True, "agent_power_actions": [],
          "scope": "One UEFI-seeded NVS page survived the user-confirmed seed->macOS->manual normal restart->direct UEFI reader route. The reader claimed currently free RAM before reading and released it. No kernel writes, late-context accessibility or failure-reset retention established."}
(out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
report = """# 普通重启 RAM 留存资格：一次通过，范围有限

用户确认直接按普通重启路线进入 UEFI Reader，未先启动其他系统，返回后日常功能正常。4264-byte 原始报告、描述文件、CRC/提交字及全部 4096-byte 已知内容独立复核一致；地图检查、认领和释放均成功。

该轮地址为 0x13fad000。Seed 对应 macOS boot 19CF41F4…，Reader 后首次采集 macOS boot 85714C42…；中断后继续时当前 boot 已为 5CC68C85…，分别记录，不将当前启动冒称 Reader 后首次启动。FAT 文件时间不用于判定先后。

证明的是这一页、这条人工普通重启路线下的留存。没有证明故障复位保留，也没有证明内核写入或低层 CR3 切换后的映射。两个原始文件继续保留在 UMaster，另已复制至此目录；本 case 单次完成，不再运行 Seed/Reader。

下一独立工作是内核自有 wired 页的写入资格及低层页表约束审计。不得根据此次通过直接开始睡眠，或沿用本地址盲映射。
"""
(out / "结论.md").write_text(report)
status_path = root.parent / "current-status.json"
status = json.loads(status_path.read_text())
(out / "status-before.json").write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n")
ram = status.setdefault("ram_retention_qual_v1", {})
ram.update({"phase": "complete_normal_restart_qualification", "hardware_qualified": True,
            "qualification_scope": result["scope"], "normal_restart_retention_verified": True,
            "failure_reset_retention_verified": False, "kernel_write_retention_verified": False,
            "manual_normal_restarts_observed": 2, "result": str(out / "result.json"),
            "case_closed_single_use": True, "power_actions": []})
status.update({"state": "UEFI seeded-page normal-restart qualification passed once; isolated kernel writer/low-level mapping review in progress. No sleep or new power authorization.",
               "next": "Prepare a kernel-owned wired-page writer and qualified reader in isolation; review IdlePML4 mapping and commit ordering before any PM hooks.",
               "updated_local": result["captured_local"]})
status_path.write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"normal_restart_retention_verified": True, "all_4096_bytes_match": True,
                  "failure_reset_verified": False, "kernel_writes_verified": False, "result": str(out / "result.json")}, ensure_ascii=False))
