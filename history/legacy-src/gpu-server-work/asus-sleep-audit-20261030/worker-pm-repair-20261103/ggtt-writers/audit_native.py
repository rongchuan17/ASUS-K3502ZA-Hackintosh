"""Exact native GGTT writer boundaries. Analysis only; never calls target code."""
from pathlib import Path
import ast
import hashlib
import json
import struct
import uuid

HERE = Path(__file__).resolve().parent
REPAIR = HERE.parent
AUDIT = REPAIR.parent
WORK = AUDIT.parent
# Reuse only the pure reader class, without running the PM audit as an import.
tree = ast.parse((REPAIR/'pm-binding/audit.py').read_text())
cls = next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Mach')
scope = {'Path':Path,'struct':struct,'uuid':uuid}
exec(compile(ast.Module(body=[cls],type_ignores=[]),'<native Mach reader>','exec'),scope)
Mach = scope['Mach']
fb = Mach(WORK/'asus-upgrade-20261029/backup/Library/Extensions/AppleIntelTGLGraphicsFramebuffer.kext/Contents/MacOS/AppleIntelTGLGraphicsFramebuffer')
tgl = Mach(WORK/'asus-upgrade-20261029/backup/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics')
assert fb.uuid=='B96A8448-9D17-3F78-B76D-15A0B359A9A0'
assert tgl.uuid=='BA3AA1C0-FE6B-33B3-9D85-73F848394E3D'
rows=[]


def check(img, address, expected, meaning):
    actual=img.read(address,len(bytes.fromhex(expected)))
    assert actual.hex()==expected,(hex(address),actual.hex(),expected)
    rows.append({'uuid':img.uuid,'address':hex(address),'bytes':expected,'meaning':meaning})


def call(img,address,target,meaning):
    assert img.call(address)==target
    check(img,address,img.read(address,5).hex(),meaning+'; target='+hex(target))


check(fb,0x63456,'498b86a80c00004885c0','restoreGTT requires saved table pointer controller+CA8')
check(fb,0x6346d,'4180beb00c000000','restoreGTT also requires saved-valid flag CB0')
check(fb,0x63495,'498bb6a00c0000','restoreGTT uses mapped GTT base CA0')
check(fb,0x6349c,'488b0831d2','restoreGTT starts at offset zero with saved entry0')
call(fb,0x634a1,0x8ded6,'restoreGTT writes first PTE through RegisterAccessManager')
call(fb,0x634d7,0x8ded6,'restoreGTT writes remaining entries through the same manager')
check(fb,0x8defe,'48890c1e','manager alternate-base branch writes a single64-bit value')
check(fb,0x8df21,'ffe0','manager primary-base branch tail-dispatches vtable138')
check(fb,0x8df90,'48891430','manager native64 target writes a single64-bit value')
call(fb,0x7735e,0x633f6,'native initialization path restores saved GTT')

# Accelerator mapping paths use direct mapped stores, rather than the FB
# manager method. Hooking that manager alone cannot serialize these writers.
check(tgl,0x10218,'4d897d30','global page table records GTT offset800000')
check(tgl,0x10220,'4d01d74d897d28','global page table stores mapped PTE base at+28')
check(tgl,0x10282,'894a048902','initialization rewrites PTE high then low')
check(tgl,0x102ec,'478974cf04438914cf','initialization writes dummy entries high then low')
check(tgl,0x10384,'41894cde0441893cde','mapRange directly writes high then low at dynamic index')
check(tgl,0x1055c,'418944d10441890cd1','mapRangeRotated directly writes high then low at dynamic index')
check(tgl,0x1066d,'44895cd70444890cd7','unmapRange directly writes dummy high then low')
check(tgl,0x106d7,'8954f70444890cf7','mapRangeDummy directly writes high then low')

out={'analysis_only':True,'native_UUIDs':[fb.uuid,tgl.uuid],'fixed_checks':len(rows),'checks':rows,
     'input_sha256':{str(p.path):hashlib.sha256(p.data).hexdigest() for p in [fb,tgl]},
     'writer_families':[
         {'name':'FB restoreGTT','first_index':0,'via':'RegisterAccessManager WriteRegister64','object_fields':['CA0','CA8','CB0','CEC'],
          'actual_sleep_call_proven':False,'caller_lock_and_power_ownership_proven':False},
         {'name':'TGL global-page-table initializer','via':'direct stores to mapped+800000','range_zero_membership_measured':False},
         {'name':'mapRange / mapRangeRotated / unmapRange / mapRangeDummy','via':'direct stores to global-table+28',
          'dynamic_ranges_can_be_assumed_exclude_zero':False,'runtime_range_or_lock_observed':False}],
     'conclusions':{'FB_manager_hook_covers_all_native_GGTT_writers':False,
                    'post_submission_repair_can_be_claimed_sufficient':False,
                    'complete_GGTT_ownership_binding_ready':False},
     'limits':['Exact writer instructions, not proof that index0 was changed in the failed sleep.',
               'Manager64 and accelerator high/low store paths differ; no universal hardware atomicity claim is made.',
               'Native ranges, lock ownership and GT/display hardware readiness still need separate binding.',
               'No PTE or hardware power-control change is proposed by this report.'],
     'EFI_writes':[],'power_actions':[]}
(HERE/'native-writers.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'native_checks':len(rows),'passed':True,'all_writer_ownership_qualified':False}))
