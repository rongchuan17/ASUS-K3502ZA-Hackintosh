"""Audit compiled PE artifacts and export a local review package, never install it."""
from pathlib import Path
import hashlib
import json
import re
import shutil
import struct
import zipfile

ROOT = Path(__file__).resolve().parent
case = json.loads((ROOT / "case.json").read_text())
baseline = json.loads((ROOT / "checks/baseline.json").read_text())
if not baseline["backup_matches"] or not baseline["source_unchanged"]:
    raise SystemExit("baseline snapshot not qualified")
checks = {name: json.loads((ROOT / f"checks/{name}.json").read_text())
          for name in ("core", "reader-entry", "seed-lifecycle")}
if not all(r["passed"] and not r["hardware_tested"] for r in checks.values()):
    raise SystemExit("host verification incomplete")
if "\nOK\n" not in (ROOT / "checks/decoder.stderr.txt").read_text():
    raise SystemExit("decoder verification incomplete")
pe = {}
for role, name, subsystem in (("seed", "AsusJournalSeed.efi", 11), ("read", "AsusJournalRead.efi", 10)):
    p = ROOT / "build" / name
    data = p.read_bytes()
    offset = struct.unpack_from("<I", data, 0x3C)[0]
    assert data[:2] == b"MZ" and data[offset:offset + 4] == b"PE\0\0"
    machine, sections, _, _, _, opt_size, _ = struct.unpack_from("<HHIIIHH", data, offset + 4)
    opt = offset + 24
    assert machine == 0x8664 and struct.unpack_from("<H", data, opt)[0] == 0x20B
    assert struct.unpack_from("<H", data, opt + 68)[0] == subsystem
    dirs = [struct.unpack_from("<II", data, opt + 112 + i * 8) for i in range(16)]
    assert dirs[1] == dirs[12] == dirs[13] == (0, 0)
    assert dirs[5][0] and dirs[5][1] >= 8
    layouts = []
    for i in range(sections):
        pos = opt + opt_size + i * 40
        section_name = data[pos:pos + 8].rstrip(b"\0").decode()
        characteristics = struct.unpack_from("<I", data, pos + 36)[0]
        assert not (characteristics & 0x20000000 and characteristics & 0x80000000)
        layouts.append({"name": section_name, "characteristics": hex(characteristics)})
    assembly = (ROOT / f"build/{role}-disassembly.txt").read_text()
    mnemonics = re.findall(r"^\s*[0-9a-f]+:\s+(?:[0-9a-f]{2}\s+)+([a-zA-Z0-9_.]+)", assembly, re.M)
    forbidden = {"inb", "inw", "inl", "insb", "insw", "insl", "outb", "outw", "outl", "outsb", "outsw", "outsl", "wbinvd", "wrmsr", "rdmsr", "cli", "sti", "hlt"}
    assert not (set(mnemonics) & forbidden)
    if role == "seed":
        assert "cpuid" in mnemonics and "clflush" in mnemonics and "mfence" in mnemonics
    else:
        assert not (set(mnemonics) & {"cpuid", "clflush", "mfence"})
    pe[name] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "subsystem": subsystem,
                "relocation_directory": dirs[5], "imports": False, "sections": layouts,
                "unsigned": dirs[4] == (0, 0), "forbidden_instructions_found": []}
review = {"case": case, "host_checks": checks, "decoder_unittest_cases": 4, "pe": pe,
          "hardware_tested": False, "retention_verified": False, "sleep_fixed": False,
          "seed_fixture_initial_ubsan_issue": "Host-array pointer expression was corrected to add a bounded offset; final lifecycle run used fatal UBSan and passed.",
          "normal_restart_qualification_required": True, "installation_authorized": False,
          "power_actions": [], "physical_writes": []}
(ROOT / "verification.json").write_text(json.dumps(review, ensure_ascii=False, indent=2) + "\n")
package = ROOT / "export" / ("ASUS-JournalQual-v1-" + case["case_uuid"].replace("-", "")[:12])
if package.exists():
    raise SystemExit("export already exists; preserve it rather than overwrite")
package.mkdir(parents=True)
for name in ("AsusJournalSeed.efi", "AsusJournalRead.efi"):
    shutil.copy2(ROOT / "build" / name, package / name)
for name in ("README.md", "case.json", "decode_result.py", "verification.json"):
    shutil.copy2(ROOT / name, package / name)
(package / "src").mkdir()
for name in ("qual_core.h", "qual_app.c", "case.h", "case.json", "build.sh", "prepare_case.py", "test_core.c", "test_reader_app.c", "test_seed_driver.c", "test_decoder.py", "decode_result.py"):
    shutil.copy2(ROOT / name, package / "src" / name)
(package / "review").mkdir()
for role in ("seed", "read"):
    for kind in ("headers", "disassembly"):
        shutil.copy2(ROOT / f"build/{role}-{kind}.txt", package / "review")
files = {str(p.relative_to(package)): hashlib.sha256(p.read_bytes()).hexdigest()
         for p in sorted(package.rglob("*")) if p.is_file()}
export = {"package": str(package), "case_uuid": case["case_uuid"], "files": files,
          "target_volume_partition_uuid": baseline["partition_uuid"],
          "proposed_new_directory": "/Volumes/OC/" + package.name,
          "existing_efi_files_to_change": [], "existing_system_files_to_change": [],
          "evidence_files_to_create_when_manually_run": [case["seed_file"], case["read_file"]],
          "baseline_snapshot": baseline["local_backup"], "baseline_config_sha256": baseline["efi_manifest"]["OC/config.plist"],
          "baseline_ng_sha256": baseline["efi_manifest"]["OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen"],
          "rollback": "Skip manual loading; after archiving remove only the newly added directory and these case-specific output files. An agreed normal reboot clears resident seed state.",
          "hardware_qualified": False, "installation_authorized": False,
          "physical_writes": [], "power_actions": []}
(package / "export-manifest.json").write_text(json.dumps(export, ensure_ascii=False, indent=2) + "\n")
archive = package.with_suffix(".zip")
with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as out:
    for p in sorted(package.rglob("*")):
        if p.is_file():
            out.write(p, p.relative_to(package.parent))
(ROOT / "export-manifest.json").write_text(json.dumps(export, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"package": str(package), "archive": str(archive), "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(), "hardware_qualified": False}, ensure_ascii=False))
