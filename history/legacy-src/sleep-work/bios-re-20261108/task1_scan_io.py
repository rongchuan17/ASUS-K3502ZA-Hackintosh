#!/usr/bin/env python3
"""task1_scan_io.py — 对每个 PE32/TE 模块穷举扫描 PM1/SMI/GPE I/O 与 PMC MMIO 写入。

覆盖两种寻址模式:
  A. 立即数:   mov dx/edx, imm16  → out
  B. 动态基址: movzx edx, word [rip+x] / mov dx, [mem] → add/sub edx,小立即数 → out
     （基址若落在本镜像 .data，直接解析字节给出最终端口值）

MMIO: movabs r64, 0xFE00xxxx + mov [r64+disp], ...；rip 相对绝对寻址。

算法: 对每个可执行节线性反汇编，逐条做轻量符号传播（const / mem@rva / reg 拷贝 /
unknown，符号带 12 条指令新鲜度窗口），在 in/out 处结算 DX 端口与 AX 值符号。

输出: task1-hits-io.txt（关注端口命中+上下文）、task1-hits-mmio.txt（PMC 空间写入）、
task1-io-coverage.txt（每模块 in/out 全量统计，证明扫描覆盖）。

纯只读，不修改任何既有文件。
"""
import os
import struct
import sys

from capstone import Cs, CS_ARCH_X86, CS_MODE_32, CS_MODE_64
from capstone import x86 as CX

HERE = os.path.dirname(os.path.abspath(__file__))
MODDIR = os.path.join(HERE, 'task1-modules')

INTEREST_LO, INTEREST_HI = 0x1800, 0x1900   # ACPI PM I/O 空间
EXTRA_INTEREST = (0xCF9,)                    # RST_CNT
MMIO_LO, MMIO_HI = 0xFE000000, 0xFE100000    # PMC 附近
MMIO_CORE_LO, MMIO_CORE_HI = 0xFE001000, 0xFE002000

# 寄存器名归一化: 任意宽度 → 64 位基名
_R64 = {'rax','rbx','rcx','rdx','rsi','rdi','rbp','rsp'}
_ALIAS = {
    'al':'rax','ax':'rax','eax':'rax','ah':'rax',
    'bl':'rbx','bx':'rbx','ebx':'rbx','bh':'rbx',
    'cl':'rcx','cx':'rcx','ecx':'rcx','ch':'rcx',
    'dl':'rdx','dx':'rdx','edx':'rdx','dh':'rdx',
    'sil':'rsi','si':'rsi','esi':'rsi',
    'dil':'rdi','di':'rdi','edi':'rdi',
    'bpl':'rbp','bp':'rbp','ebp':'rbp',
    'spl':'rsp','sp':'rsp','esp':'rsp',
}


def norm_reg(name):
    if name in _R64:
        return name
    if name in _ALIAS:
        return _ALIAS[name]
    if len(name) >= 2 and name[0] == 'r' and name[1:].isdigit():
        return name                     # r8..r15
    if len(name) == 3 and name[0] == 'r' and name[1:].rstrip('dwb') != name[1:]\
            and name[1:-1].isdigit() and name[-1] in 'dwb':
        return name[:-1]                # r8d/r8w/r8b -> r8
    return None


def load_sections(data):
    """返回 (sections, machine)。支持 PE32/PE32+ 与 TE。"""
    if data[:2] == b'MZ':
        e_lfanew = struct.unpack_from('<I', data, 0x3C)[0]
        coff = e_lfanew + 4
        machine = struct.unpack_from('<H', data, coff)[0]
        num = struct.unpack_from('<H', data, coff + 2)[0]
        opt_size = struct.unpack_from('<H', data, coff + 16)[0]
        sect = coff + 20 + opt_size
    elif data[:2] == b'VZ':
        machine = struct.unpack_from('<H', data, 2)[0]
        num = data[4]
        sect = 0x20 if machine == 0x8664 else 0x1C
    else:
        raise ValueError('not PE/TE')
    sections = []
    for i in range(num):
        s = sect + i * 40
        if s + 40 > len(data):
            break
        name = data[s:s + 8].rstrip(b'\x00').decode('ascii', 'ignore')
        vsize = struct.unpack_from('<I', data, s + 8)[0]
        vaddr = struct.unpack_from('<I', data, s + 12)[0]
        rawsize = struct.unpack_from('<I', data, s + 16)[0]
        rawptr = struct.unpack_from('<I', data, s + 20)[0]
        ch = struct.unpack_from('<I', data, s + 36)[0]
        sections.append(dict(name=name, vaddr=vaddr, vsize=vsize,
                             rawptr=rawptr, rawsize=rawsize, ch=ch))
    return sections, machine


def rva_to_off(sections, rva):
    for s in sections:
        if s['vaddr'] <= rva < s['vaddr'] + max(s['vsize'], s['rawsize']):
            return s['rawptr'] + (rva - s['vaddr'])
    return None


def read_data(data, sections, rva, size):
    off = rva_to_off(sections, rva)
    if off is None or off + size > len(data):
        return None
    return data[off:off + size]


# ---------- 符号传播 ----------

def combine(sym, op, imm):
    """sym op imm 的静态合并。"""
    if sym is None:
        return None
    if sym[0] == 'c':
        v = sym[1]
        if op == 'add':
            return ('c', (v + imm) & 0xFFFFFFFFFFFFFFFF)
        if op == 'sub':
            return ('c', (v - imm) & 0xFFFFFFFFFFFFFFFF)
        if op == 'or':
            return ('c', v | imm)
        if op == 'and':
            return ('c', v & imm)
        if op == 'xor':
            return ('c', v ^ imm)
        return None
    if sym[0] == 'm' and op in ('add', 'sub'):
        off = sym[3] + (imm if op == 'add' else -imm)
        return ('m', sym[1], sym[2], off)
    if sym[0] == 'r':
        return combine_lookup(sym[1], op, imm, 0)
    return None


def combine_lookup(reg, op, imm, depth, state=None):
    # 占位，实际在 Scanner 内实现（需要 state）
    raise NotImplementedError


class Scanner:
    def __init__(self, data, sections, machine, modname):
        self.data = data
        self.sections = sections
        self.modname = modname
        mode = CS_MODE_64 if machine == 0x8664 else CS_MODE_32
        self.md = Cs(CS_ARCH_X86, mode)
        self.md.detail = True
        self.state = {}          # reg64 -> sym
        self.age = {}            # reg64 -> insn index
        self.idx = 0
        self.hits_io = []        # (rva, text, port_desc, val_desc, ctx)
        self.hits_mmio = []      # (rva, text, addr, size, kind, ctx)
        self.coverage = []       # 全部 in/out 记录

    def set_reg(self, reg, sym):
        self.state[reg] = sym
        self.age[reg] = self.idx

    def get(self, reg):
        if reg not in self.state:
            return None
        if self.idx - self.age.get(reg, self.idx) > 12:
            return None
        return self.state[reg]

    def resolve(self, sym, depth=0):
        if sym is None:
            return None
        if sym[0] == 'c':
            return sym[1]
        if sym[0] == 'm':
            rva, size, off = sym[1], sym[2], sym[3]
            raw = read_data(self.data, self.sections, rva, size)
            if raw is None:
                return ('mem', rva, off)
            val = int.from_bytes(raw, 'little')
            return val + off
        if sym[0] == 'r' and depth < 4:
            nxt = self.get(sym[1])
            if nxt is not None and nxt != sym:
                return self.resolve(nxt, depth + 1)
        return None

    def fmt(self, sym):
        if sym is None:
            return 'unknown'
        if sym[0] == 'c':
            return f'0x{sym[1]:X}'
        if sym[0] == 'm':
            rva, size, off = sym[1], sym[2], sym[3]
            raw = read_data(self.data, self.sections, rva, size)
            if raw is None:
                return f'mem[rva 0x{rva:X}]{off:+d}'
            val = int.from_bytes(raw, 'little')
            return f'mem[rva 0x{rva:X}]={val:#x}{off:+d}'
        if sym[0] == 'r':
            return f'reg {sym[1]}'
        return 'unknown'

    def op_reg(self, op):
        if op.type == CX.X86_OP_REG:
            return norm_reg(self.md.reg_name(op.reg))
        return None

    def op_mem_rip(self, ins, op):
        m = op.mem
        if m.base == CX.X86_REG_RIP:
            return ins.address + ins.size + m.disp
        return None

    def combine2(self, sym, op, imm, depth=0):
        if sym is None:
            return None
        if sym[0] == 'c':
            return combine(sym, op, imm)
        if sym[0] == 'm' and op in ('add', 'sub'):
            off = sym[3] + (imm if op == 'add' else -imm)
            return ('m', sym[1], sym[2], off)
        if sym[0] == 'r' and depth < 4:
            nxt = self.get(sym[1])
            if nxt is not None and nxt != sym:
                return self.combine2(nxt, op, imm, depth + 1)
        return None

    def run(self):
        for s in self.sections:
            if not (s['ch'] & 0x20000000):     # IMAGE_SCN_MEM_EXECUTE
                continue
            code = self.data[s['rawptr']:s['rawptr'] + s['rawsize']]
            vaddr = s['vaddr']
            insns = list(self.md.disasm(code, vaddr))
            # 第一遍: 收集全部指令文本供上下文引用
            texts = {ins.address: f"{ins.mnemonic} {ins.op_str}" for ins in insns}
            addrs = [ins.address for ins in insns]
            for ins in insns:
                self.idx += 1
                self.step(ins, texts, addrs)

    def step(self, ins, texts, addrs):
        m = ins.mnemonic
        ops = ins.operands
        # ---- 结束符: 清状态 ----
        if m in ('ret', 'retf', 'int3', 'ud2', 'hlt'):
            self.state.clear()
            self.age.clear()
            return
        # ---- 端口 I/O ----
        if m in ('out', 'in'):
            port = None
            port_sym = None
            val_sym = None
            if m == 'out':
                # 端口 = ops[0]（imm 或 dx）；值 = ops[1]
                if len(ops) >= 1 and ops[0].type == CX.X86_OP_IMM:
                    port_sym = ('c', ops[0].imm)
                    port = ops[0].imm
                elif len(ops) >= 1 and ops[0].type == CX.X86_OP_REG:
                    port_sym = self.get(norm_reg(self.md.reg_name(ops[0].reg)))
                    port = self.resolve(port_sym)
                if len(ops) >= 2 and ops[1].type == CX.X86_OP_REG:
                    vr = norm_reg(self.md.reg_name(ops[1].reg))
                    if vr:
                        val_sym = self.get(vr)
            else:
                # 端口 = ops[1]（imm 或 dx）；目标 = ops[0]
                if len(ops) >= 2 and ops[1].type == CX.X86_OP_IMM:
                    port_sym = ('c', ops[1].imm)
                    port = ops[1].imm
                elif len(ops) >= 2 and ops[1].type == CX.X86_OP_REG:
                    port_sym = self.get(norm_reg(self.md.reg_name(ops[1].reg)))
                    port = self.resolve(port_sym)
                if len(ops) >= 1 and ops[0].type == CX.X86_OP_REG:
                    vr = norm_reg(self.md.reg_name(ops[0].reg))
                    if vr:
                        self.set_reg(vr, None)   # in 的结果不可静态推算
            self.coverage.append((ins.address, m, port, self.fmt(port_sym), self.fmt(val_sym)))
            if port is not None and (INTEREST_LO <= port < INTEREST_HI or port in EXTRA_INTEREST):
                self.hits_io.append((ins.address, m, port, port_sym, val_sym))
            elif port_sym is not None and (port_sym[0] in ('m', 'r') or port is None):
                # 动态基址: 无论结算结果是否落在关注区，一律记录（.data 基址可能是运行时写入）
                self.hits_io.append((ins.address, m, port, port_sym, val_sym))

        # ---- MMIO 内存写 ----
        if len(ops) >= 1 and ops[0].type == CX.X86_OP_MEM:
            # 判定是否为写（第二个操作数是源）
            is_write = m in ('mov', 'movabs', 'and', 'or', 'xor', 'add', 'sub', 'inc', 'dec',
                             'neg', 'not', 'xchg', 'movzx') and len(ops) >= 2
            if m in ('inc', 'dec', 'neg', 'not'):
                is_write = True
            if is_write:
                addr = self.mem_addr(ins, ops[0])
                if addr is not None and MMIO_LO <= addr < MMIO_HI:
                    size = ops[0].size
                    self.hits_mmio.append((ins.address, addr, size, m))

        # ---- 符号更新 ----
        if m == 'call':
            for r in ('rax', 'rcx', 'rdx', 'r8', 'r9', 'r10', 'r11'):
                self.set_reg(r, None)
            return
        if m in ('mov', 'movabs') and len(ops) == 2:
            dst = self.op_reg(ops[0])
            if dst:
                if ops[1].type == CX.X86_OP_IMM:
                    self.set_reg(dst, ('c', ops[1].imm & 0xFFFFFFFFFFFFFFFF))
                elif ops[1].type == CX.X86_OP_REG:
                    src = norm_reg(self.md.reg_name(ops[1].reg))
                    if src and src != dst:
                        self.set_reg(dst, ('r', src))
                    elif src == dst:
                        pass  # 自赋值不动
                elif ops[1].type == CX.X86_OP_MEM:
                    rva = self.op_mem_rip(ins, ops[1])
                    if rva is not None:
                        size = min(ops[1].size, 4)
                        self.set_reg(dst, ('m', rva, size, 0))
                    else:
                        self.set_reg(dst, None)
            return
        if m in ('movzx', 'movsx', 'movsxd') and len(ops) == 2:
            dst = self.op_reg(ops[0])
            if dst:
                if ops[1].type == CX.X86_OP_MEM:
                    rva = self.op_mem_rip(ins, ops[1])
                    if rva is not None:
                        size = min(ops[1].size, 4)
                        self.set_reg(dst, ('m', rva, size, 0))
                    else:
                        self.set_reg(dst, None)
                elif ops[1].type == CX.X86_OP_REG:
                    src = norm_reg(self.md.reg_name(ops[1].reg))
                    if src and src != dst:
                        self.set_reg(dst, ('r', src))
            return
        if m == 'lea' and len(ops) == 2:
            dst = self.op_reg(ops[0])
            if dst and ops[1].type == CX.X86_OP_MEM:
                rva = self.op_mem_rip(ins, ops[1])
                if rva is not None:
                    self.set_reg(dst, ('c', rva & 0xFFFFFFFFFFFFFFFF))
                else:
                    base = ops[1].mem.base
                    bname = norm_reg(self.md.reg_name(base)) if base else None
                    bsym = self.get(bname) if bname else None
                    if bsym and bsym[0] == 'c':
                        addr = bsym[1] + ops[1].mem.disp
                        idx = ops[1].mem.index
                        iname = norm_reg(self.md.reg_name(idx)) if idx else None
                        isym = self.get(iname) if iname else None
                        if idx and (isym is None or isym[0] != 'c'):
                            self.set_reg(dst, None)
                        else:
                            if idx:
                                addr += isym[1] * ops[1].mem.scale
                            self.set_reg(dst, ('c', addr & 0xFFFFFFFFFFFFFFFF))
                    else:
                        self.set_reg(dst, None)
            return
        if m in ('add', 'sub', 'or', 'and', 'xor') and len(ops) == 2:
            if ops[0].type == CX.X86_OP_REG:
                dst = norm_reg(self.md.reg_name(ops[0].reg))
                if dst:
                    if ops[1].type == CX.X86_OP_IMM:
                        cur = self.get(dst)
                        self.set_reg(dst, self.combine2(cur, m, ops[1].imm))
                    elif ops[1].type == CX.X86_OP_REG:
                        src = norm_reg(self.md.reg_name(ops[1].reg))
                        cur, sv = self.get(dst), self.get(src) if src else None
                        if cur and cur[0] == 'c' and sv and sv[0] == 'c':
                            self.set_reg(dst, combine(cur, m, sv[1]))
                        else:
                            self.set_reg(dst, None)
            return
        if m in ('inc', 'dec') and ops and ops[0].type == CX.X86_OP_REG:
            dst = norm_reg(self.md.reg_name(ops[0].reg))
            if dst:
                self.set_reg(dst, self.combine2(self.get(dst), 'add' if m == 'inc' else 'sub', 1))
            return
        if m in ('xchg',) and len(ops) == 2:
            a = self.op_reg(ops[0])
            b = self.op_reg(ops[1])
            if a and b:
                sa, sb = self.get(a), self.get(b)
                self.set_reg(a, sb)
                self.set_reg(b, sa)
            return
        if m in ('pop',) and ops and ops[0].type == CX.X86_OP_REG:
            dst = norm_reg(self.md.reg_name(ops[0].reg))
            if dst:
                self.set_reg(dst, None)
            return
        if m in ('imul', 'mul', 'div', 'idiv'):
            self.set_reg('rax', None)
            self.set_reg('rdx', None)
            return
        if m in ('shl', 'shr', 'sar', 'sal', 'rol', 'ror', 'neg', 'not'):
            if ops and ops[0].type == CX.X86_OP_REG:
                dst = norm_reg(self.md.reg_name(ops[0].reg))
                if dst:
                    self.set_reg(dst, None)
            return

    def mem_addr(self, ins, op):
        m = op.mem
        if m.base == CX.X86_REG_RIP:
            return ins.address + ins.size + m.disp
        if m.base == 0 and m.index == 0:
            return m.disp & 0xFFFFFFFFFFFFFFFF   # 绝对寻址 (moffs)
        if m.base:
            bname = norm_reg(self.md.reg_name(m.base))
            bsym = self.get(bname) if bname else None
            if bsym and bsym[0] == 'c':
                addr = bsym[1] + m.disp
                if m.index:
                    iname = norm_reg(self.md.reg_name(m.index))
                    isym = self.get(iname) if iname else None
                    if isym and isym[0] == 'c':
                        addr += isym[1] * m.scale
                    else:
                        return None
                return addr & 0xFFFFFFFFFFFFFFFF
        return None


def main():
    manifest = open(os.path.join(MODDIR, 'manifest.txt')).read().splitlines()
    rows = [l.split('\t') for l in manifest if l and not l.startswith('#')]
    io_out = open(os.path.join(HERE, 'task1-hits-io.txt'), 'w')
    mmio_out = open(os.path.join(HERE, 'task1-hits-mmio.txt'), 'w')
    cov_out = open(os.path.join(HERE, 'task1-io-coverage.txt'), 'w')

    total_hits_io = 0
    total_hits_mmio = 0
    for r in rows:
        sha, size, kind, machine, guid, name, source, fn = r
        path = os.path.join(MODDIR, fn)
        data = open(path, 'rb').read()
        try:
            sections, mach = load_sections(data)
        except Exception as e:
            print(f"跳过 {name} ({fn}): {e}")
            continue
        sc = Scanner(data, sections, mach, name or fn)
        sc.run()
        cov_out.write(f"{name or guid}\t{guid}\t{fn}\tin/out 总数={len(sc.coverage)}\n")
        for addr, m, port, ps, vs in sc.coverage:
            cov_out.write(f"  {addr:05X} {m} port={port if port is not None else ps}\n")
        if sc.hits_io:
            io_out.write(f"\n{'='*70}\n模块 {name}  GUID={guid}  文件={fn}\n")
            for addr, m, port, port_sym, val_sym in sc.hits_io:
                io_out.write(f"--- RVA 0x{addr:X}  {m}  port={port if port is not None else self_fmt(sc, port_sym)}"
                             f"  port_sym={sc.fmt(port_sym)}  val_sym={sc.fmt(val_sym)}\n")
                dump_ctx(sc, io_out, addr)
                total_hits_io += 1
        if sc.hits_mmio:
            mmio_out.write(f"\n{'='*70}\n模块 {name}  GUID={guid}  文件={fn}\n")
            for addr, maddr, size, mn in sc.hits_mmio:
                core = ' [核心区]' if MMIO_CORE_LO <= maddr < MMIO_CORE_HI else ''
                mmio_out.write(f"--- RVA 0x{addr:X}  {mn} → 0x{maddr:X} ({size}B){core}\n")
                dump_ctx(sc, mmio_out, addr)
                total_hits_mmio += 1
    io_out.close()
    mmio_out.close()
    cov_out.close()
    print(f"I/O 关注命中: {total_hits_io} 处 → task1-hits-io.txt")
    print(f"MMIO 写入命中: {total_hits_mmio} 处 → task1-hits-mmio.txt")


def self_fmt(sc, sym):
    return sc.fmt(sym) if sym is not None else 'unknown'


def dump_ctx(sc, out, rva):
    """命中位置前后各 10 条指令。"""
    for s in sc.sections:
        if not (s['ch'] & 0x20000000):
            continue
        code = sc.data[s['rawptr']:s['rawptr'] + s['rawsize']]
        vaddr = s['vaddr']
        insns = list(sc.md.disasm(code, vaddr))
        texts = [(ins.address, f"{ins.mnemonic} {ins.op_str}") for ins in insns]
        for i, (a, t) in enumerate(texts):
            if a == rva:
                lo, hi = max(0, i - 10), min(len(texts), i + 11)
                for j in range(lo, hi):
                    mark = '>>>' if j == i else '   '
                    out.write(f"{mark} {texts[j][0]:05X}: {texts[j][1]}\n")
                return
        break


if __name__ == '__main__':
    main()
