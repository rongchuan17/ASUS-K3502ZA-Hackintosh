"""Offline decoder; identity is supplied by the pre-sleep receipt, never inferred as trusted."""
import argparse
import json
from pathlib import Path
import struct
import uuid
import zlib

HEADER=struct.Struct('<8sII16s16s16sIIII')
RECORD=struct.Struct('<16s16s16sQIIQII')
DESC=struct.Struct('<8sII16sQIIIIII')
REPORT=struct.Struct('<8sII16s144sIIQQQQIIIIQ4096sII')
UNKNOWN=0xffffffff
EVENTS={1:'ready',2:'armed',3:'cancelled',10:'sleep_cpu_entry',11:'idle_kernel_entry',20:'callback_entry',
        21:'rtc_1f_entry',22:'rtc_1f_return',30:'legacy_entry',31:'legacy_return',40:'pm1a_write_entry',
        41:'pm1a_write_return',42:'pm1b_write_entry',43:'pm1b_write_return',50:'extended_entry',
        51:'extended_return',52:'extended_control_write_entry',53:'extended_control_write_return',
        60:'callback_return',70:'sleep_cpu_return',71:'idle_kernel_return',255:'writer_fault'}


def committed(data):
    if len(data)<8:return False
    crc,commit=struct.unpack_from('<II',data,len(data)-8)
    return crc==zlib.crc32(data[:-8]) and commit==(crc^0xffffffff)


def header(data, expected):
    if len(data)!=80 or not committed(data):raise ValueError('invalid/torn header')
    m,v,n,c,b,g,rs,cap,_,_=HEADER.unpack(data)
    if (m,v,n,rs,cap)!=(b'ASJRN003',3,80,80,50):raise ValueError('unsupported layout')
    ids=tuple(uuid.UUID(expected[k]).bytes for k in ('case_uuid','boot_uuid','generation_uuid'))
    if (c,b,g)!=ids or any(x==bytes(16) for x in ids):raise ValueError('identity mismatch')
    return ids


def input_valid(data, expected):
    if len(data)!=144:raise ValueError('input length')
    d=data[:64]
    if not committed(d):raise ValueError('descriptor commit')
    m,v,n,c,address,ps,line,crc,reserved,_,_=DESC.unpack(d)
    if (m,v,n,c,ps,reserved)!=(b'ASJSD003',3,64,uuid.UUID(expected['case_uuid']).bytes,4096,0):
        raise ValueError('descriptor identity/layout')
    if not (0x1000000<=address<=0x100000000-4096 and address%4096==0 and 16<=line<=256 and line&(line-1)==0):
        raise ValueError('descriptor range')
    header(data[64:],expected)
    if crc!=zlib.crc32(data[64:]):raise ValueError('header/descriptor binding')
    return address


def decode_page(page, expected):
    if len(page)!=4096:raise ValueError('page length')
    ids=header(page[:80],expected)
    rows=[];reason='capacity';started=None;state=None;branch=None;callback=False;returned=False;fault=False
    rtc_depth=False;branch_returned=False;pending_write=None;armed=False;cancelled=False;nonlocal_possible=False
    for sequence in range(1,51):
        block=page[80+(sequence-1)*80:80+sequence*80]
        if block==bytes(80):reason='empty_tail';break
        if not committed(block):reason='torn_or_corrupt_tail';break
        c,b,g,seq,event,s,aux,_,_=RECORD.unpack(block)
        if (c,b,g)!=ids:reason='record_identity_mismatch';break
        if seq!=sequence:reason='noncontiguous_sequence';break
        if event not in EVENTS:reason='unknown_event';break
        valid=not (fault or cancelled or returned)
        if event==1:valid=valid and sequence==1 and s==UNKNOWN
        elif event==2:valid=valid and sequence==2 and rows[0]['event']=='ready' and s==UNKNOWN;armed=valid
        elif event==3:valid=valid and armed and not started and s==UNKNOWN;cancelled=valid
        elif event in (10,11):valid=valid and armed and not started and s==UNKNOWN;started=event if valid else started
        elif event==20:
            valid=valid and bool(started) and not callback and 0<=s<=255
            if valid:callback=True;state=s
        elif event==21:valid=valid and callback and s==state and not rtc_depth and not branch and aux==31;rtc_depth=valid
        elif event==22:valid=valid and rtc_depth and s==state and aux==31;rtc_depth=False if valid else rtc_depth
        elif event in (30,50):
            valid=valid and callback and not rtc_depth and not branch and s==state and 1<=s<=3
            if valid:branch=event
        elif event in (31,51):
            valid=valid and branch==({31:30,51:50}[event]) and s==state and not branch_returned and not pending_write
            branch_returned=valid
        elif event in (40,42,52):
            valid=valid and callback and not branch_returned and not pending_write and s==state and branch== (50 if event==52 else 30)
            if valid:pending_write=event
        elif event in (41,43,53):
            valid=valid and pending_write==event-1 and s==state and aux<=0xffffffff
            if valid:pending_write=None
        elif event==60:
            valid=valid and callback and s==state and not rtc_depth and not pending_write and (not branch or branch_returned)
            if valid:callback=False
        elif event in (70,71):
            valid=valid and started==({70:10,71:11}[event]) and s==(state if state is not None else UNKNOWN)
            if event==71:valid=valid and not callback and not pending_write and not rtc_depth
            if valid:
                # Native S3 resume restores the saved outer stack and may skip nested returns.
                nonlocal_possible=bool(event==70 and (callback or pending_write or (branch and not branch_returned)))
                returned=True
        elif event==255:valid=bool(rows) and s==UNKNOWN and aux in (1,2,3);fault=valid
        if not valid:reason='invalid_event_transition';break
        rows.append({'sequence':seq,'event':EVENTS[event],'acpi_state':None if s==UNKNOWN else s,'aux':aux})
    return {'records':rows,'stop_reason':reason,'lowlevel_return_recorded':returned,
            'native_stack_restore_can_explain_skipped_inner_returns':nonlocal_possible,
            'writer_fault_recorded':fault,'sleep_success':False,'failure_reset_retention_verified':False,
            'warning':'Only positive committed events are evidence. Missing events do not prove nonexecution. A low-level return is also possible when sleep fails. CRC is not authentication.'}


def decode_report(data, expected, expected_input):
    if len(data)!=REPORT.size or not committed(data):raise ValueError('invalid/torn report')
    m,v,n,c,inp,outcome,flags,ms,als,fs,allocated,gate,bad,crc,memtype,attrs,page,_,_=REPORT.unpack(data)
    if (m,v,n,c)!=(b'ASJSRD03',3,4344,uuid.UUID(expected['case_uuid']).bytes):raise ValueError('report identity/layout')
    if inp!=expected_input:raise ValueError('input differs from external receipt')
    address=input_valid(inp,expected)
    result={'outcome':outcome,'flags':flags,'map_status':hex(ms),'allocation_status':hex(als),
            'free_status':hex(fs),'gate':gate,'address':hex(address),'sleep_success':False}
    if outcome==5:
        if not (flags==15 and ms==als==fs==gate==0 and allocated==address and bad==UNKNOWN
                and memtype==7 and attrs&8 and not attrs&(0x8000000000000000|0x2000|0x20000)
                and crc==zlib.crc32(page) and page[:80]==inp[64:]):raise ValueError('contradictory captured-page report')
        result['journal']=decode_page(page,expected)
    elif outcome not in range(1,9) or flags&~15:raise ValueError('unsupported outcome/flags')
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('report',type=Path);p.add_argument('--receipt',type=Path,required=True)
    p.add_argument('--input',type=Path,required=True);a=p.parse_args();expected=json.loads(a.receipt.read_text())
    print(json.dumps(decode_report(a.report.read_bytes(),expected,a.input.read_bytes()),indent=2))
