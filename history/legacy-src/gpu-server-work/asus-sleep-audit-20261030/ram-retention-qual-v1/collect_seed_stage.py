"""Archive the seed artifact and registry metadata. Never maps or reads physical RAM."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
import re
import struct
import subprocess
import uuid
import zlib
from decode_result import DESC, pattern

root = Path(__file__).resolve().parent
case = json.loads((root / "case.json").read_text())
export = json.loads((root / "export-manifest.json").read_text())
volume = Path("/Volumes/OC")
runtime = json.loads((root / "checks/baseline.json").read_text())
installation = Path((root / "latest-installation.txt").read_text().strip())
before = json.loads((installation.parent / "runtime-before-seed.json").read_text())
if runtime["boot_uuid"] == before["boot_uuid"]:
    raise SystemExit("no new macOS boot identity; seed route not qualified")
if not (runtime["backup_matches"] and runtime["source_unchanged"] and runtime["repair_markers_match"] and runtime["boot_args_match"]):
    raise SystemExit("baseline qualification failed")
if (volume / case["read_file"]).exists():
    raise SystemExit("reader output already exists; preserve and stop")
for name in ("AsusJournalSeed.efi", "AsusJournalRead.efi"):
    p = Path(export["proposed_new_directory"]) / name
    if hashlib.sha256(p.read_bytes()).hexdigest() != export["files"][name]:
        raise SystemExit("installed tool hash mismatch")
data = (volume / case["seed_file"]).read_bytes()
if len(data) != DESC.size:
    raise SystemExit("seed descriptor length mismatch")
magic, version, size, identity, address, page_size, line, page_crc, reserved, crc, commit = DESC.unpack(data)
valid = ((magic, version, size, identity, page_size, reserved) ==
         (b"ASJQSD01", 1, 64, uuid.UUID(case["case_uuid"]).bytes, 4096, 0))
valid = valid and 0x1000000 <= address <= 0x100000000 - 4096 and address % 4096 == 0
valid = valid and 16 <= line <= 256 and line & (line - 1) == 0
valid = valid and page_crc == zlib.crc32(pattern(case["case_uuid"]))
valid = valid and crc == zlib.crc32(data[:-8]) and commit == (crc ^ 0xFFFFFFFF)
if not valid:
    raise SystemExit("seed descriptor validation failed")
command = ["/usr/sbin/ioreg", "-p", "IODeviceTree", "-r", "-n", case["case_uuid"].upper(), "-l", "-w0"]
raw = subprocess.run(command, capture_output=True, text=True, check=True).stdout
tables = re.findall(r'"table" = <([0-9a-fA-F]+)>', raw)
guids = re.findall(r'"guid" = <([0-9a-fA-F]+)>', raw)
if len(tables) != 1 or len(guids) != 1:
    raise SystemExit("configuration-table metadata not unique")
if bytes.fromhex(guids[0]) != uuid.UUID(case["case_uuid"]).bytes_le or len(bytes.fromhex(tables[0])) != 8:
    raise SystemExit("configuration-table GUID/layout mismatch")
table_address = struct.unpack("<Q", bytes.fromhex(tables[0]))[0]
if table_address != address:
    raise SystemExit("configuration-table pointer differs from seed descriptor")
out = root / ("qualification-" + datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d-%H%M%S")) / "seed-stage"
out.mkdir(parents=True)
(out / case["seed_file"]).write_bytes(data)
(out / "configuration-table.txt").write_text(raw)
(out / "runtime.json").write_text(json.dumps(runtime, ensure_ascii=False, indent=2) + "\n")
result = {"captured_local": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
          "case_uuid": case["case_uuid"], "pre_seed_boot_uuid": before["boot_uuid"],
          "seed_macos_boot_uuid": runtime["boot_uuid"], "seed_descriptor_valid": True,
          "seed_sha256": hashlib.sha256(data).hexdigest(), "page_address": hex(address),
          "expected_page_crc": hex(page_crc), "cache_line": line,
          "configuration_table_metadata_matches": True, "table_address": hex(table_address),
          "registry_metadata_only": True, "physical_page_read_by_this_collection": False,
          "loaded_ng_uuid": runtime["loaded_ng_uuid"], "repair_markers_match": True,
          "user_confirmation": "路线正确、无 STOP、上述功能正常",
          "user_confirmed_route": "UEFI Seed then directly UMaster macOS; no STOP; cursor, window dragging, brightness, audio, touch and video normal",
          "exact_console_seed_ready_text_confirmed": False,
          "reader_output_absent": True, "seed_stage_qualified": True,
          "restart_retention_verified": False, "failure_reset_retention_verified": False,
          "sleep_success": False, "agent_power_actions": [],
          "scope": "Valid seed descriptor and matching configuration-table metadata reached a new macOS boot. No physical RAM read, present NVS ownership proof, cross-reset retention or sleep success is inferred."}
(out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
(root / "latest-qualification.txt").write_text(str(out.parent) + "\n")
status_path = root.parent / "current-status.json"
status = json.loads(status_path.read_text())
(out / "status-before.json").write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n")
status.update({"boot_session": runtime["boot_uuid"], "latest_observed_boot_session": runtime["boot_uuid"],
               "loaded_uuid": runtime["loaded_ng_uuid"], "currently_loaded_ng_uuid": runtime["loaded_ng_uuid"],
               "current_runtime_observation": str(out / "runtime.json"), "updated_local": result["captured_local"],
               "state": "Seed descriptor and configuration-table metadata qualified in new baseline macOS boot; awaiting second already-authorized user-manual normal restart and reader; zero sleep.",
               "next": "User normal restart directly to UEFI Shell; run AsusJournalRead.efi once for this case, then return to macOS for archival and decoding. Do not reload Seed or perform sleep."})
ram = status.setdefault("ram_retention_qual_v1", {})
ram.update({"phase": "awaiting_user_manual_reader", "seed_stage_qualified": True,
            "seed_stage_result": str(out / "result.json"), "manual_normal_restarts_observed": 1,
            "hardware_qualified": False, "restart_retention_verified": False,
            "user_daily_functions_confirmed": True, "power_actions": []})
status_path.write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"seed_stage_qualified": True, "boot_uuid": runtime["boot_uuid"],
                  "configuration_table_matches": True, "address": hex(address),
                  "retention_verified": False, "result": str(out / "result.json")}, ensure_ascii=False))
