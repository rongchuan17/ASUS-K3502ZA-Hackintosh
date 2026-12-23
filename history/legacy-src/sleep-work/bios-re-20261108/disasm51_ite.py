#!/usr/bin/env python3
"""Disassemble selected file ranges in an ITE banked MCS-51 firmware image."""

import argparse
import re
from pathlib import Path


# One row per high nibble. Placeholders describe the operands in byte order.
OPCODE_ROWS = (
    (
        "NOP | AJMP {page} | LJMP {addr} | RR A | INC A | INC {d} | INC @R0 | INC @R1 | "
        "INC R0 | INC R1 | INC R2 | INC R3 | INC R4 | INC R5 | INC R6 | INC R7"
    ),
    (
        "JBC {bit},{rel2} | ACALL {page} | LCALL {addr} | RRC A | DEC A | DEC {d} | DEC @R0 | "
        "DEC @R1 | DEC R0 | DEC R1 | DEC R2 | DEC R3 | DEC R4 | DEC R5 | DEC R6 | DEC R7"
    ),
    (
        "JB {bit},{rel2} | AJMP {page} | RET | RL A | ADD A,#{d} | ADD A,{d} | ADD A,@R0 | "
        "ADD A,@R1 | ADD A,R0 | ADD A,R1 | ADD A,R2 | ADD A,R3 | ADD A,R4 | ADD A,R5 | "
        "ADD A,R6 | ADD A,R7"
    ),
    (
        "JNB {bit},{rel2} | ACALL {page} | RETI | RLC A | ADDC A,#{d} | ADDC A,{d} | "
        "ADDC A,@R0 | ADDC A,@R1 | ADDC A,R0 | ADDC A,R1 | ADDC A,R2 | ADDC A,R3 | "
        "ADDC A,R4 | ADDC A,R5 | ADDC A,R6 | ADDC A,R7"
    ),
    (
        "JC {rel} | AJMP {page} | ORL {d},A | ORL {d},#{d2} | ORL A,#{d} | ORL A,{d} | "
        "ORL A,@R0 | ORL A,@R1 | ORL A,R0 | ORL A,R1 | ORL A,R2 | ORL A,R3 | ORL A,R4 | "
        "ORL A,R5 | ORL A,R6 | ORL A,R7"
    ),
    (
        "JNC {rel} | ACALL {page} | ANL {d},A | ANL {d},#{d2} | ANL A,#{d} | ANL A,{d} | "
        "ANL A,@R0 | ANL A,@R1 | ANL A,R0 | ANL A,R1 | ANL A,R2 | ANL A,R3 | ANL A,R4 | "
        "ANL A,R5 | ANL A,R6 | ANL A,R7"
    ),
    (
        "JZ {rel} | AJMP {page} | XRL {d},A | XRL {d},#{d2} | XRL A,#{d} | XRL A,{d} | "
        "XRL A,@R0 | XRL A,@R1 | XRL A,R0 | XRL A,R1 | XRL A,R2 | XRL A,R3 | XRL A,R4 | "
        "XRL A,R5 | XRL A,R6 | XRL A,R7"
    ),
    (
        "JNZ {rel} | ACALL {page} | ORL C,{bit} | JMP @A+DPTR | MOV A,#{d} | MOV {d},#{d2} | "
        "MOV @R0,#{d} | MOV @R1,#{d} | MOV R0,#{d} | MOV R1,#{d} | MOV R2,#{d} | "
        "MOV R3,#{d} | MOV R4,#{d} | MOV R5,#{d} | MOV R6,#{d} | MOV R7,#{d}"
    ),
    (
        "SJMP {rel} | AJMP {page} | ANL C,{bit} | MOVC A,@A+PC | DIV AB | MOV {d2},{d} | "
        "MOV {d},@R0 | MOV {d},@R1 | MOV {d},R0 | MOV {d},R1 | MOV {d},R2 | MOV {d},R3 | "
        "MOV {d},R4 | MOV {d},R5 | MOV {d},R6 | MOV {d},R7"
    ),
    (
        "MOV DPTR,#{addr} | ACALL {page} | MOV {bit},C | MOVC A,@A+DPTR | SUBB A,#{d} | "
        "SUBB A,{d} | SUBB A,@R0 | SUBB A,@R1 | SUBB A,R0 | SUBB A,R1 | SUBB A,R2 | "
        "SUBB A,R3 | SUBB A,R4 | SUBB A,R5 | SUBB A,R6 | SUBB A,R7"
    ),
    (
        "ORL C,/{bit} | AJMP {page} | MOV C,{bit} | INC DPTR | MUL AB | .DB a5 | "
        "MOV @R0,{d} | MOV @R1,{d} | MOV R0,{d} | MOV R1,{d} | MOV R2,{d} | MOV R3,{d} | "
        "MOV R4,{d} | MOV R5,{d} | MOV R6,{d} | MOV R7,{d}"
    ),
    (
        "ANL C,/{bit} | ACALL {page} | CPL {bit} | CPL C | CJNE A,#{d},{rel2} | "
        "CJNE A,{d},{rel2} | CJNE @R0,#{d},{rel2} | CJNE @R1,#{d},{rel2} | "
        "CJNE R0,#{d},{rel2} | CJNE R1,#{d},{rel2} | CJNE R2,#{d},{rel2} | "
        "CJNE R3,#{d},{rel2} | CJNE R4,#{d},{rel2} | CJNE R5,#{d},{rel2} | "
        "CJNE R6,#{d},{rel2} | CJNE R7,#{d},{rel2}"
    ),
    (
        "PUSH {d} | AJMP {page} | CLR {bit} | CLR C | SWAP A | XCH A,{d} | XCH A,@R0 | "
        "XCH A,@R1 | XCH A,R0 | XCH A,R1 | XCH A,R2 | XCH A,R3 | XCH A,R4 | XCH A,R5 | "
        "XCH A,R6 | XCH A,R7"
    ),
    (
        "POP {d} | ACALL {page} | SETB {bit} | SETB C | DA A | DJNZ {d},{rel2} | XCHD A,@R0 | "
        "XCHD A,@R1 | DJNZ R0,{rel} | DJNZ R1,{rel} | DJNZ R2,{rel} | DJNZ R3,{rel} | "
        "DJNZ R4,{rel} | DJNZ R5,{rel} | DJNZ R6,{rel} | DJNZ R7,{rel}"
    ),
    (
        "MOVX A,@DPTR | AJMP {page} | MOVX A,@R0 | MOVX A,@R1 | CLR A | MOV A,{d} | "
        "MOV A,@R0 | MOV A,@R1 | MOV A,R0 | MOV A,R1 | MOV A,R2 | MOV A,R3 | MOV A,R4 | "
        "MOV A,R5 | MOV A,R6 | MOV A,R7"
    ),
    (
        "MOVX @DPTR,A | ACALL {page} | MOVX @R0,A | MOVX @R1,A | CPL A | MOV {d},A | "
        "MOV @R0,A | MOV @R1,A | MOV R0,A | MOV R1,A | MOV R2,A | MOV R3,A | MOV R4,A | "
        "MOV R5,A | MOV R6,A | MOV R7,A"
    ),
)

OPCODES = [template for row in OPCODE_ROWS for template in row.split(" | ")]
OPERAND_BYTES = {"d": 1, "d2": 2, "bit": 1, "addr": 2, "page": 1, "rel": 1, "rel2": 2}
LENGTHS = [
    1 + max((OPERAND_BYTES[name] for name in re.findall(r"{(\w+)}", template)), default=0)
    for template in OPCODES
]


def cpu_pc(offset):
    """Map a flash file offset to the CPU's 16-bit program counter."""
    return offset if offset < 0x8000 else 0x8000 | (offset & 0x7FFF)


def relative_target(pc_after_instruction, displacement):
    if displacement >= 0x80:
        displacement -= 0x100
    return (pc_after_instruction + displacement) & 0xFFFF


def decode(instruction, pc):
    """Format one complete instruction at the given CPU PC."""
    opcode, first, second = (instruction + b"\0\0")[:3]
    end_pc = pc + len(instruction)
    bit_byte = 0x20 + first // 8 if first < 0x80 else first & 0xF8
    return OPCODES[opcode].format(
        d=f"{first:02x}",
        d2=f"{second:02x}",
        bit=f"{bit_byte:02x}.{first & 7}",
        addr=f"{(first << 8) | second:04x}",
        page=f"{(end_pc & 0xF800) | ((opcode & 0xE0) << 3) | first:04x}",
        rel=f"{relative_target(end_pc, first):04x}",
        rel2=f"{relative_target(end_pc, second):04x}",
    )


def listing(data, start, size):
    end = start + size
    offset = start
    while offset < end:
        length = LENGTHS[data[offset]]
        instruction = data[offset:min(offset + length, end)]
        pc = cpu_pc(offset)
        if len(instruction) == length:
            assembly = decode(instruction, pc)
        else:
            assembly = f".DB {instruction.hex(' ')}  [truncated instruction]"
        print(f"{offset:05x}  {pc:04x}  {instruction.hex(' '):8}  {assembly}")
        offset += length


def hex_number(value):
    try:
        return int(value, 16)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"expected a hexadecimal number: {value}") from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    parser.add_argument(
        "ranges", type=hex_number, nargs="+", metavar="HEX",
        help="one or more pairs of FILE_OFFSET BYTE_COUNT, both hexadecimal",
    )
    args = parser.parse_args()
    if len(args.ranges) % 2:
        parser.error("supply both FILE_OFFSET and BYTE_COUNT for each range")
    try:
        data = args.firmware.read_bytes()
    except OSError as error:
        parser.error(str(error))
    if len(data) > 0x20000:
        parser.error("this ITE layout supports images up to 128 KiB")

    ranges = list(zip(args.ranges[::2], args.ranges[1::2]))
    for start, size in ranges:
        if start < 0 or size <= 0 or start + size > len(data):
            parser.error(f"range {start:#x} + {size:#x} is outside the image or empty")
        # A linear listing must stay inside one mapping window.
        if start // 0x8000 != (start + size - 1) // 0x8000:
            parser.error(f"range {start:#x} + {size:#x} crosses a bank boundary; split it")

    print("FILE   PC    BYTES     INSTRUCTION (branch operands use CPU PC)")
    for start, size in ranges:
        listing(data, start, size)


if __name__ == "__main__":
    main()
