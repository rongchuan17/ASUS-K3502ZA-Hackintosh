#!/usr/bin/env python3
"""disasm51.py — 极简 8051 反汇编器（覆盖常用指令，未知 opcode 标 db）。

用法:
    python3 disasm51.py <bin> <起始> <字节数>     # 线性反汇编一段
    python3 disasm51.py <bin> list <addr> ...      # 反汇编指定地址
"""
import sys

# 8051 指令集（opcode -> (mnemonic, 操作数格式, 字节数)）
# fmt: 'A'=ACC, 'Rn', '@Ri', 'direct', '#imm', 'rel', 'addr16', 'bit', '/bit', 'DPTR'
OPS = {
    0x00: ('NOP', '', 1),
    0x02: ('LJMP', 'addr16', 3),
    0x01: ('AJMP', 'addr11', 2),
    # 寄存器/内存 MOV 等
    0x74: ('MOV', 'A,#imm', 2),
    0x75: ('MOV', 'direct,#imm', 3),
    0x76: ('MOV', '@R0,#imm', 2),
    0x77: ('MOV', '@R1,#imm', 2),
    0x78: ('MOV', 'R0,#imm', 2), 0x79: ('MOV', 'R1,#imm', 2),
    0x7A: ('MOV', 'R2,#imm', 2), 0x7B: ('MOV', 'R3,#imm', 2),
    0x7C: ('MOV', 'R4,#imm', 2), 0x7D: ('MOV', 'R5,#imm', 2),
    0x7E: ('MOV', 'R6,#imm', 2), 0x7F: ('MOV', 'R7,#imm', 2),
    0xE5: ('MOV', 'A,direct', 2), 0xF5: ('MOV', 'direct,A', 2),
    0xE6: ('MOV', 'A,@R0', 1), 0xE7: ('MOV', 'A,@R1', 1),
    0xF6: ('MOV', '@R0,A', 1), 0xF7: ('MOV', '@R1,A', 1),
    0xE8: ('MOV', 'A,R0', 1), 0xE9: ('MOV', 'A,R1', 1),
    0xEA: ('MOV', 'A,R2', 1), 0xEB: ('MOV', 'A,R3', 1),
    0xEC: ('MOV', 'A,R4', 1), 0xED: ('MOV', 'A,R5', 1),
    0xEE: ('MOV', 'A,R6', 1), 0xEF: ('MOV', 'A,R7', 1),
    0xF8: ('MOV', 'R0,A', 1), 0xF9: ('MOV', 'R1,A', 1),
    0xFA: ('MOV', 'R2,A', 1), 0xFB: ('MOV', 'R3,A', 1),
    0xFC: ('MOV', 'R4,A', 1), 0xFD: ('MOV', 'R5,A', 1),
    0xFE: ('MOV', 'R6,A', 1), 0xFF: ('MOV', 'R7,A', 1),
    0x85: ('MOV', 'direct,direct', 3),
    0x90: ('MOV', 'DPTR,#imm16', 3),
    0x93: ('MOVC', 'A,@A+DPTR', 1),
    0xE0: ('MOVX', 'A,@DPTR', 1), 0xF0: ('MOVX', '@DPTR,A', 1),
    0xE2: ('MOVX', 'A,@R0', 1), 0xE3: ('MOVX', 'A,@R1', 1),
    0xF2: ('MOVX', '@R0,A', 1), 0xF3: ('MOVX', '@R1,A', 1),
    # 算术
    0x24: ('ADD', 'A,#imm', 2), 0x25: ('ADD', 'A,direct', 2),
    0x26: ('ADD', 'A,@R0', 1), 0x27: ('ADD', 'A,@R1', 1),
    0x28: ('ADD', 'A,R0', 1), 0x29: ('ADD', 'A,R1', 1),
    0x2A: ('ADD', 'A,R2', 1), 0x2B: ('ADD', 'A,R3', 1),
    0x2C: ('ADD', 'A,R4', 1), 0x2D: ('ADD', 'A,R5', 1),
    0x2E: ('ADD', 'A,R6', 1), 0x2F: ('ADD', 'A,R7', 1),
    0x04: ('INC', 'A', 1), 0x05: ('INC', 'direct', 2),
    0x06: ('INC', '@R0', 1), 0x07: ('INC', '@R1', 1),
    0x08: ('INC', 'R0', 1), 0x09: ('INC', 'R1', 1),
    0x0A: ('INC', 'R2', 1), 0x0B: ('INC', 'R3', 1),
    0x0C: ('INC', 'R4', 1), 0x0D: ('INC', 'R5', 1),
    0x0E: ('INC', 'R6', 1), 0x0F: ('INC', 'R7', 1),
    0x14: ('DEC', 'A', 1), 0x15: ('DEC', 'direct', 2),
    0x16: ('DEC', '@R0', 1), 0x17: ('DEC', '@R1', 1),
    0x18: ('DEC', 'R0', 1), 0x19: ('DEC', 'R1', 1),
    0x1A: ('DEC', 'R2', 1), 0x1B: ('DEC', 'R3', 1),
    0x1C: ('DEC', 'R4', 1), 0x1D: ('DEC', 'R5', 1),
    0x1E: ('DEC', 'R6', 1), 0x1F: ('DEC', 'R7', 1),
    0xE4: ('CLR', 'A', 1), 0xF4: ('CPL', 'A', 1),
    0x23: ('RL', 'A', 1), 0x03: ('RR', 'A', 1),
    0x33: ('RLC', 'A', 1), 0x13: ('RRC', 'A', 1),
    # 逻辑
    0x54: ('ANL', 'A,#imm', 2), 0x55: ('ANL', 'A,direct', 2),
    0x56: ('ANL', 'A,@R0', 1), 0x57: ('ANL', 'A,@R1', 1),
    0x44: ('ORL', 'A,#imm', 2), 0x45: ('ORL', 'A,direct', 2),
    0x46: ('ORL', 'A,@R0', 1), 0x47: ('ORL', 'A,@R1', 1),
    0x64: ('XRL', 'A,#imm', 2), 0x65: ('XRL', 'A,direct', 2),
    0x66: ('XRL', 'A,@R0', 1), 0x67: ('XRL', 'A,@R1', 1),
    # 跳转
    0x12: ('LCALL', 'addr16', 3),
    0x11: ('ACALL', 'addr11', 2),
    0x22: ('RET', '', 1), 0x32: ('RETI', '', 1),
    0x60: ('JZ', 'rel', 2), 0x70: ('JNZ', 'rel', 2),
    0x40: ('JC', 'rel', 2), 0x50: ('JNC', 'rel', 2),
    0x80: ('SJMP', 'rel', 2),
    0xB5: ('CJNE', 'A,direct,rel', 3),
    0xBF: ('CJNE', 'R7,#imm,rel', 3),
    0xBE: ('CJNE', 'R6,#imm,rel', 3),
    0xBD: ('CJNE', 'R5,#imm,rel', 3),
    0xBC: ('CJNE', 'R4,#imm,rel', 3),
    0xBB: ('CJNE', 'R3,#imm,rel', 3),
    0xBA: ('CJNE', 'R2,#imm,rel', 3),
    0xB9: ('CJNE', 'R1,#imm,rel', 3),
    0xB8: ('CJNE', 'R0,#imm,rel', 3),
    0xD5: ('DJNZ', 'direct,rel', 3),
    0xDF: ('DJNZ', 'R7,rel', 2),
    0xDE: ('DJNZ', 'R6,rel', 2),
    0xDD: ('DJNZ', 'R5,rel', 2),
    0xDC: ('DJNZ', 'R4,rel', 2),
    0xDB: ('DJNZ', 'R3,rel', 2),
    0xDA: ('DJNZ', 'R2,rel', 2),
    0xD9: ('DJNZ', 'R1,rel', 2),
    0xD8: ('DJNZ', 'R0,rel', 2),
    # 位操作
    0xC0: ('PUSH', 'direct', 2), 0xD0: ('POP', 'direct', 2),
    0xC2: ('CLR', 'bit', 2), 0xD2: ('SETB', 'bit', 2),
    0x20: ('JB', 'bit,rel', 3), 0x30: ('JNB', 'bit,rel', 3),
    0x10: ('JBC', 'bit,rel', 3),
    # 交换
    0xC5: ('XCH', 'A,direct', 2),
    0xC6: ('XCH', 'A,@R0', 1), 0xC7: ('XCH', 'A,@R1', 1),
    0xC8: ('XCH', 'A,R0', 1), 0xC9: ('XCH', 'A,R1', 1),
    0xD6: ('XCHD', 'A,@R0', 1), 0xD7: ('XCHD', 'A,@R1', 1),
    # 其它
    0xA3: ('INC', 'DPTR', 1),
    0xC3: ('CLR', 'C', 1), 0xD3: ('SETB', 'C', 1),
    0xB3: ('CPL', 'C', 1),
    0x92: ('MOV', 'bit,C', 2), 0xA2: ('MOV', 'C,bit', 2),
    0x62: ('XRL', 'direct,A', 2), 0x52: ('ANL', 'direct,A', 2), 0x42: ('ORL', 'direct,A', 2),
    0xD4: ('DA', 'A', 1),
    0x84: ('DIV', 'AB', 1), 0xA4: ('MUL', 'AB', 1),
}

def disasm_one(data, addr):
    op = data[addr]
    if op not in OPS:
        return (f'DB 0x{op:02X}', 1)
    mnem, fmt, n = OPS[op]
    args = ''
    if n == 2:
        b = data[addr+1]
        if fmt == 'rel': args = f'{signed(b):+d} (-> 0x{(addr+2+signed(b))&0xffff:04x})'
        elif fmt == 'addr11': args = f'0x{((addr+2)&0xf800 | (op&0xe0)<<3 | b):04x}'
        elif fmt in ('A,#imm',): args = f'A, #{b:02X}h'
        elif fmt.endswith(',#imm'): args = f'{fmt[:-5]}, #{b:02X}h'
        elif 'imm16' in fmt: args = f'#{b:02X}h'
        elif fmt == 'direct': args = f'0x{b:02X}h'
        elif fmt == 'bit': args = f'0x{b:02X}h'
        else: args = f'0x{b:02X}h'
    elif n == 3:
        b1, b2 = data[addr+1], data[addr+2]
        if fmt == 'addr16': args = f'0x{b1<<8|b2:04X}h'
        elif fmt == 'direct,#imm': args = f'0x{b1:02X}h, #{b2:02X}h'
        elif fmt == 'direct,direct': args = f'0x{b1:02X}h, 0x{b2:02X}h'
        elif fmt == 'A,direct,rel': args = f'A, 0x{b1:02X}h, {signed(b2):+d}'
        elif fmt == 'direct,rel': args = f'0x{b1:02X}h, {signed(b2):+d}'
        elif fmt == 'bit,rel': args = f'0x{b1:02X}h, {signed(b2):+d}'
        else: args = f'0x{b1:02X}h, 0x{b2:02X}h'
    return (f'{mnem} {args}'.strip(), n)

def signed(b): return b - 256 if b >= 128 else b

def main():
    path = sys.argv[1]
    data = open(path, 'rb').read()
    if sys.argv[2] == 'list':
        addrs = [int(a, 16) for a in sys.argv[3:]]
        for addr in addrs:
            ins, n = disasm_one(data, addr)
            print(f'0x{addr:04X}: {ins}')
        return
    start = int(sys.argv[2], 16)
    count = int(sys.argv[3], 16)
    addr = start
    end = min(start + count, len(data))
    while addr < end:
        ins, n = disasm_one(data, addr)
        print(f'0x{addr:04X}: {ins}')
        addr += n

if __name__ == '__main__':
    main()
