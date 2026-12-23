#!/usr/bin/env python3
"""Verify extractor boundaries and the committed B366 inventory, offline only."""
import hashlib
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
api = runpy.run_path(str(HERE / "inventory.py"))
checks = []


def passed(name, evidence):
    checks.append({"name": name, "passed": True, "evidence": evidence})


sample = r'''// thread_call_allocate(fake, nullptr);
const char *s = "thread_call_enter(fake)";
/* thread_call_cancel_wait(fake); */
static void owner()
{
  auto call = thread_call_allocate([](void *, void *) {
    nested(1, 2); // thread_call_free(fake)
    const char *literal = "}, \\\" literal";
  }, nullptr);
  thread_call_enter1_delayed(call, (void *)17, deadline);
}
'''
masked = api["mask_noncode"](sample)
sites = list(api["API_RE"].finditer(masked))
assert len(sites) == 2
assert [m.group().split("(")[0].strip() for m in sites] == ["thread_call_allocate", "thread_call_enter1_delayed"]
assert len(masked) == len(sample)
assert [i for i, ch in enumerate(masked) if ch == "\n"] == [i for i, ch in enumerate(sample) if ch == "\n"]
passed("comments_strings_and_line_offsets", "Fake API tokens in line/block comments and escaped strings excluded; byte/line positions preserved")

parts = []
for m in sites:
    op = masked.find("(", m.start())
    end = api["matching"](masked, op)
    parts.append(api["split_arguments"](masked, op, end))
assert list(map(len, parts)) == [2, 3]
passed("nested_lambda_arguments", "Multiline lambda and nested calls do not split the allocation argument; enter1_delayed retains 3 arguments")

spans = api["function_spans"](sample, masked)
assert [p["name"] for p in spans] == ["owner"]
assert all(spans[0]["body_start"] < m.start() < spans[0]["end"] for m in sites)
passed("enclosing_function_and_multiline_body", "Lambda call site is attributed to owner, not mistaken for an independent top-level function")

for broken in ("/* missing close", '"missing close'):
    try:
        api["mask_noncode"](broken)
    except ValueError:
        continue
    raise AssertionError("malformed lexical input was accepted")
passed("malformed_lexical_input_rejected", "Unterminated block comment/string rejected")

original_pin = api["build"].__globals__["SOURCE_SHA"]
api["build"].__globals__["SOURCE_SHA"] = "0" * 64
try:
    api["build"]()
except ValueError as error:
    assert "source hash changed" in str(error)
else:
    raise AssertionError("changed source identity accepted")
finally:
    api["build"].__globals__["SOURCE_SHA"] = original_pin
passed("source_identity_is_fail_closed", "Mismatched source hash rejected before annotations can be reused")

data = api["build"]()
output = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
committed = (HERE / "worker-coverage-B366.json").read_text()
assert output == committed
assert data["summary"]["allocation_site_count"] == 18
assert data["summary"]["enter_site_count"] == 22
assert data["summary"]["cancel_or_free_site_count"] == 0
assert data["summary"]["worker_count"] == 15
assert all(w["allocation_sites"] and w["enter_sites"] for w in data["workers"])
assert all(s["enclosing_function"] for s in data["sites"])
passed("pinned_B366_output_reproducible", data["summary"])

workers = {w["id"]: w for w in data["workers"]}
assert workers["retry"]["boot_gate"]["status"] == "enter-disabled-under-archived-boot-args"
assert workers["retry"]["allocation_sites"] == [588] and workers["retry"]["enter_sites"] == [856]
assert workers["legacy-aux-backlight"]["boot_gate"]["status"] == "allocation-and-enter-disabled-under-archived-boot-args"
assert workers["v60-monitor"]["boot_gate"]["status"].startswith("allocation-disabled")
assert workers["v45-child-check"]["boot_gate"]["status"].startswith("allocation-disabled")
assert any(b["name"] == "Gen11::asusHwSetBacklight" for b in data["synchronous_boundaries"])
assert len(data["outside_primary_file_scan"]["sites"]) == 4
assert not data["summary"]["runtime_active_workers_proven"]
assert not data["summary"]["whole_driver_lifecycle_coverage_proven"]
passed("scope_and_inactive_branch_distinctions", "Allocated retry handle is distinguished from disabled scheduling; legacy AUX differs from synchronous ASUS AUX; external xpApply sites are explicitly outside primary counts")

report = {"passed": True, "checks": checks, "inventory_sha256": hashlib.sha256(committed.encode()).hexdigest(),
          "power_actions": [], "EFI_writes": [], "proof_boundary": "Extractor and pinned source inventory verified; no runtime/native PM/hardware readiness claim"}
(HERE / "verification.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"passed": True, "checks": len(checks), "report": str(HERE / "verification.json")}, ensure_ascii=False))
