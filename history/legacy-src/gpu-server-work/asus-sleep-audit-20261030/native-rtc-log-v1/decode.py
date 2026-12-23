"""Offline native AppleRTC registration-log decoder. Never reads RTC hardware."""
import json,re

RTC_UUID='0774141D-5C4D-3358-9664-E597F882147A'
KERNEL_UUID='1291D44A-C0CD-3AC7-A9E4-CA2749B33959'
PATTERN=re.compile(r'^RTC: registered tracepoint handler 0x([0-9a-fA-F]{8}) 0x([0-9a-fA-F]{8})\s*$')

def decode(text,boot_uuid):
    accepted=[];rejected=[];malformed=0
    for line in text.splitlines():
        try: row=json.loads(line)
        except (ValueError,TypeError): malformed+=1;continue
        if not isinstance(row,dict): malformed+=1;continue
        message=row.get('eventMessage','')
        if not isinstance(message,str) or 'registered tracepoint handler' not in message: continue
        match=PATTERN.fullmatch(message)
        identity=(row.get('bootUUID','').upper()==boot_uuid.upper() and
                  row.get('senderImageUUID','').upper()==RTC_UUID and
                  row.get('processImageUUID','').upper()==KERNEL_UUID and row.get('processID')==0)
        if not match or not identity:
            rejected.append({'timestamp':row.get('timestamp'),'bootUUID':row.get('bootUUID'),'message':message,'identity_valid':identity});continue
        # start loads native little-endian B0/B4 words then BSWAPs both
        # before registering/logging; formatted words are ordered B0..B7.
        raw=bytes.fromhex(match[1]+match[2])
        accepted.append({'timestamp':row.get('timestamp'),'bootUUID':row['bootUUID'],
                         'raw_b0_b7':raw.hex(),'pci_word':int(match[1],16),
                         'phase_word':int(match[2],16),'phase_low_byte':raw[7]})
    good=len(accepted)==1 and not rejected and not malformed
    return {'channel_qualified':good,'accepted':accepted,'rejected':rejected,
            'malformed_lines':malformed,'raw_b0_b7':accepted[0]['raw_b0_b7'] if good else None,
            'warning':'Native startup registration values, not a fault stack, atomic snapshot, sleep success, or proof of UEFI bank equivalence.'}
