#!/usr/bin/env python3
"""Decode an RTS5811/FT9366 usbmon capture into a readable command trace.

    re/ft9366_decode.py captures/01-init.pcapng            # full trace
    re/ft9366_decode.py captures/01-init.pcapng --stats    # opcode / register histogram
    re/ft9366_decode.py captures/01-init.pcapng --images out/   # dump image frames as .pgm

Wire format (bulk EP 0x01 out, 0x82 in). Byte 0 = opcode, byte 1 = ~opcode.
Names are guesses from traffic — fix them as the RE progresses.
"""
import subprocess
import sys
from collections import Counter
from pathlib import Path

# opcode -> (name, response length or None)
OPS = {
    0x04: "RD16",    # 04 fb AAAA NNNN        -> N x u16 BE
    0x05: "WR16",    # 05 fa AAAA NNNN VVVV.. (write N u16 at AAAA)
    0x06: "BURST",   # 06 f9 AAAA NNNN        -> N x u16 (image frame)
    0x08: "RD8",     # 08 f7 RR 00 00         -> 1 byte
    0x09: "WR8",     # 09 f6 RR VV
    0x5A: "SPI_CS_ON?",   # 5a a5 00
    0xA5: "SPI_CS_OFF?",  # a5 5a 00
    0xC0: "CMD_C0",  # c0 3f 00
    0xC2: "CMD_C2",
    0xC4: "CMD_C4",
    0x4C: "BRIDGE_STATUS?",  # 4c 5a 01 00 -> 04 00 00 04
    0x44: "BRIDGE_44?",
    0x4B: "BRIDGE_4B?",
}


def transfers(pcap):
    out = subprocess.run(
        ["tshark", "-r", pcap, "-Y", "usb.data_len>0 && usb.transfer_type==0x03",
         "-T", "fields", "-e", "frame.time_relative", "-e", "usb.endpoint_address",
         "-e", "usb.capdata"],
        capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) == 3 and parts[2]:
            yield float(parts[0]), int(parts[1], 16), bytes.fromhex(parts[2])


def describe(cmd):
    op = cmd[0]
    name = OPS.get(op, f"OP_{op:02x}")
    if len(cmd) > 1 and cmd[1] != (~op & 0xFF):
        name += "(!chk)"
    a = cmd[2:]
    if op in (0x04, 0x06) and len(a) >= 4:
        return f"{name} @{a[0]:02x}{a[1]:02x} n={int.from_bytes(a[2:4], 'big')}"
    if op == 0x05 and len(a) >= 4:
        vals = " ".join(a[i:i + 2].hex() for i in range(4, len(a), 2))
        return f"{name} @{a[0]:02x}{a[1]:02x} = {vals}"
    if op == 0x08:
        return f"{name} r{a[0]:02x}"
    if op == 0x09:
        return f"{name} r{a[0]:02x} = {a[1]:02x}"
    return f"{name} {a.hex()}"


def main():
    pcap = sys.argv[1]
    stats = "--stats" in sys.argv
    imgdir = sys.argv[sys.argv.index("--images") + 1] if "--images" in sys.argv else None
    ops, regs = Counter(), Counter()
    last, nimg = None, 0
    for t, ep, data in transfers(pcap):
        if ep == 0x01:
            last = data
            ops[OPS.get(data[0], f"OP_{data[0]:02x}")] += 1
            if data[0] in (0x04, 0x05, 0x06):
                regs[f"{OPS[data[0]]} @{data[2]:02x}{data[3]:02x}"] += 1
            elif data[0] in (0x08, 0x09):
                regs[f"{OPS[data[0]]} r{data[2]:02x}"] += 1
            if not stats:
                print(f"{t:10.6f} > {describe(data)}")
        elif ep == 0x82:
            if len(data) > 64:
                nimg += 1
                if imgdir:
                    save_pgm(Path(imgdir) / f"frame{nimg:03d}.pgm", data)
                if not stats:
                    print(f"{t:10.6f} < FRAME #{nimg} {len(data)}B")
            elif not stats:
                print(f"{t:10.6f} <   {data.hex()}")
    if stats:
        print("opcodes:")
        for k, v in ops.most_common():
            print(f"  {v:6d} {k}")
        print("registers:")
        for k, v in regs.most_common(40):
            print(f"  {v:6d} {k}")
        print(f"frames: {nimg}")


def save_pgm(path, data, w=64):
    """Frame = u16 BE pixels; width is a guess (5120 px -> 64x80)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    px = [int.from_bytes(data[i:i + 2], "big") for i in range(0, len(data) - 1, 2)]
    h = len(px) // w
    lo, hi = min(px), max(px) or 1
    body = bytes(int((p - lo) * 255 / max(hi - lo, 1)) for p in px[:w * h])
    path.write_bytes(f"P5 {w} {h} 255\n".encode() + body)


if __name__ == "__main__":
    main()
