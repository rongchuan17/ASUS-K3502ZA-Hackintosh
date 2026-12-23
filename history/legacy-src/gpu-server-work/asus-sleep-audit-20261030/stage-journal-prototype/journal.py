"""Offline record format only. No memory mapping, UEFI, kernel or hardware backend."""
import struct,zlib,uuid
MAGIC=b'ASJRN001'
HEADER=struct.Struct('<8s16s16s')
BODY=struct.Struct('<QIIQ') # sequence, stage, ACPI state or UNKNOWN, auxiliary
RECORD=struct.Struct('<QIIQII')
UNKNOWN=0xffffffff
STAGES={1:'armed',2:'rtc_trace_returned',3:'rtc_alarm_returned',4:'acpi_entry',5:'before_sleep_enable',6:'lowlevel_returned'}
def header(case,boot):return HEADER.pack(MAGIC,uuid.UUID(case).bytes,uuid.UUID(boot).bytes)
def record(seq,stage,state=UNKNOWN,aux=0):
 if seq<=0 or stage not in STAGES:raise ValueError('invalid record')
 body=BODY.pack(seq,stage,state,aux);crc=zlib.crc32(body)
 return body+struct.pack('<II',crc,crc^0xffffffff)
def decode(data,case,boot):
 if len(data)<HEADER.size:raise ValueError('incomplete header')
 magic,c,b=HEADER.unpack_from(data)
 if magic!=MAGIC or c!=uuid.UUID(case).bytes or b!=uuid.UUID(boot).bytes:raise ValueError('identity mismatch')
 rows=[];offset=HEADER.size;last=0;reason='end'
 while offset<len(data):
  block=data[offset:offset+RECORD.size]
  if len(block)!=RECORD.size:reason='incomplete tail';break
  seq,stage,state,aux,crc,commit=RECORD.unpack(block)
  if crc!=zlib.crc32(block[:BODY.size]) or commit!=(crc^0xffffffff):reason='invalid/uncommitted tail';break
  if seq<=last or stage not in STAGES:reason='invalid sequence/stage';break
  rows.append(dict(sequence=seq,stage=STAGES[stage],acpi_state=None if state==UNKNOWN else state,aux=aux));last=seq;offset+=RECORD.size
 return dict(records=rows,stop_reason=reason,untrusted_tail_bytes=len(data)-offset,
             warning='Validated record bytes only; absence of a stage does not prove nonexecution. No retention or actual sleep evidence established.')
