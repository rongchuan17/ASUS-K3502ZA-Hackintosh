#!/usr/bin/env python3
"""Stage exact-build XNU PM1 and wake probes and manage their Linux RTC receipt."""

import argparse
import binascii
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import secrets
import shutil
import subprocess
import sys
import tempfile


COLLECTION = Path("/System/Library/KernelCollections/BootKernelExtensions.kc")
COLLECTION_SHA = "21d6da1c4c3e7b72dddf5144da8a4c4b48e294249a16018a5006b61bb2155ccc"
COMMENT = "K3502ZA early XNU wake marker (25G241 RTC74)"
PM1_COMMENT = "K3502ZA native PM1 outw marker (25G241 RTC74)"
ORIGINAL = bytes.fromhex(
    "48 8d 05 a6 0d ec ff 48 8b 50 02 b8 40 00 00 00 c6 44 02 05 89 "
    "0f 00 1d d7 0d ec ff 48 8b 25 94 0d ec ff"
)
REPLACEMENT = bytes.fromhex(
    "48 8b 15 a8 0d ec ff c6 42 45 89 b0 7e e6 74 b0 b9 e6 75 66 90"
) + ORIGINAL[21:]
NVRAM_GUID = "7C436110-AB2A-4BBB-A880-FE41995C9F82"
CONFLICTS = {
    "-ngreenwakevec", "-ngreenpmiosnap", "-ngreensleepcap", "-ngreenpmcon",
    "-ngreenigpud3", "-ngreenecs3req", "-ngreenptsmark",
}

NVRAM = Path("/sys/bus/nvmem/devices")
BOOT_ID = Path("/proc/sys/kernel/random/boot_id")
START = 0x78 - 0x0E
SIZE = 7
PM1_SIZE = 9
RTC_WINDOW = 0x60 - 0x0E
RTC_WINDOW_SIZE = 0x20
ARMED = 0xA6
REACHED = 0xB9

# Keep the port I/O implementation available when this script is copied alone.
RTC_QUALIFIER_SOURCE = r"""
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/io.h>
#include <unistd.h>

enum { first = 0x60, length = 0x20, cmos_base = 0x0e };

int main(int argc, char **argv) {
    int check_port74 = argc == 3 && strcmp(argv[2], "--read-only-74") == 0;
    int read_only = check_port74 || (argc == 3 && strcmp(argv[2], "--read-only") == 0);
    unsigned short index_port = read_only && !check_port74 ? 0x72 : 0x74;
    if (argc != 2 && !read_only && !(argc == 3 && strcmp(argv[2], "--with-pm1") == 0)) {
        fprintf(stderr, "usage: %s <rtc_cmos nvmem file> [--with-pm1|--read-only|--read-only-74]\n", argv[0]);
        return 2;
    }
    int fd = open(argv[1], (read_only ? O_RDONLY : O_RDWR) | O_CLOEXEC);
    if (fd < 0) {
        perror("open rtc_cmos nvmem");
        return 1;
    }
    uint8_t before[length], after[length];
    if (pread(fd, before, sizeof(before), first - cmos_base) != sizeof(before)) {
        fprintf(stderr, "cannot read the lower CMOS reference window\n");
        close(fd);
        return 1;
    }
    uint8_t seen[256] = {0};
    unsigned distinct = 0;
    for (unsigned i = 0; i < length; ++i) {
        distinct += !seen[before[i]];
        seen[before[i]] = 1;
    }
    if (distinct < 3 && !read_only) {
        fprintf(stderr, "reference window has too little variation to qualify the alias\n");
        close(fd);
        return 1;
    }
    if (ioperm(index_port, 2, 1) != 0) {
        perror("ioperm RTC index/data");
        close(fd);
        return 1;
    }
    int result = 1;
    uint8_t alternate[2][length];
    for (unsigned pass = 0; pass < 2; ++pass) {
        for (unsigned i = 0; i < length; ++i) {
            outb((uint8_t)(first + i), index_port);
            alternate[pass][i] = inb(index_port + 1);
        }
    }
    int reference_stable = pread(fd, after, sizeof(after), first - cmos_base) == sizeof(after)
                           && memcmp(before, after, sizeof(before)) == 0;
    int alternate_stable = memcmp(alternate[0], alternate[1], length) == 0;
    int matches = memcmp(before, alternate[0], length) == 0;
    if (read_only) {
        printf("index_port=0x%02x data_port=0x%02x\n", index_port, index_port + 1);
        puts("index  rtc_cmos  port_pass1  port_pass2");
        for (unsigned i = 0; i < length; ++i)
            printf("0x%02x   %02x        %02x          %02x\n", first + i, before[i],
                   alternate[0][i], alternate[1][i]);
        printf("reference_stable=%d alternate_stable=%d matches=%d distinct=%u\n",
               reference_stable, alternate_stable, matches, distinct);
    }
    if (!reference_stable || !alternate_stable || !matches || distinct < 3) {
        fprintf(stderr, "RTC alias not qualified; no CMOS data writes were attempted\n");
        goto done;
    }
    if (read_only) {
        result = 0;
        goto done;
    }

    /* Check each selected byte with the same two port writes as the probe. */
    const uint8_t indices[] = {0x7e, 0x76, 0x77};
    unsigned count = argc == 3 ? sizeof(indices) : 1;
    for (unsigned i = 0; i < count; ++i) {
        uint8_t index = indices[i];
        const uint8_t original = before[index - first];
        const uint8_t sample = original ^ 0x5a;
        outb(index, index_port);
        outb(sample, index_port + 1);
        int observed = pread(fd, after, sizeof(after), first - cmos_base) == sizeof(after);
        int restored = pwrite(fd, &original, 1, index - cmos_base) == 1;
        if (observed && after[index - first] == sample) {
            after[index - first] = original;
            observed = memcmp(before, after, sizeof(before)) == 0;
        } else {
            observed = 0;
        }
        if (!restored || pread(fd, after, sizeof(after), first - cmos_base) != sizeof(after)
            || memcmp(before, after, sizeof(before)) != 0) {
            fprintf(stderr, "RTC qualification did not restore the original window; stop and preserve the receipt\n");
            goto done;
        }
        if (!observed) {
            fprintf(stderr, "alternate RTC write did not change exactly the intended byte (0x%02x)\n", index);
            goto done;
        }
    }
    puts("alternate RTC index/data ports verified in S0; original bytes restored");
    result = 0;

done:
    if (ioperm(index_port, 2, 0) != 0) {
        perror("revoke RTC port access");
        result = 1;
    }
    close(fd);
    return result;
}
"""


def checked_image(collection):
    image = collection.read_bytes()
    if hashlib.sha256(image).hexdigest() != COLLECTION_SHA:
        raise ValueError("BootKC SHA-256 与本机审阅的 25G241 不匹配")
    return image


def wake_patch(image):
    if len(ORIGINAL) != len(REPLACEMENT) or image.count(ORIGINAL) != 1:
        raise ValueError("保护恢复指令匹配数或替换长度异常")
    return ORIGINAL, REPLACEMENT


def pm1_patch(image):
    # BootKC file offsets. The relative distances match the loaded __text.
    entry, resume = 0x2C95DF, 0x2C961C
    port, gate, output = 0x2C9743, 0x2C9763, 0x2C97E3
    clear, low, high = 0x2C9823, 0x2C9883, 0x2C9B41
    nop13 = bytes.fromhex("66 66 66 66 2e 0f 1f 84 00 00 00 00 00")
    nop15 = b"\x66\x66" + nop13
    original = image[entry:high + len(nop15)]
    replacement = bytearray(original)

    def branch(opcode, start, target, width=1):
        op = bytes.fromhex(opcode)
        return op + (target - start - len(op) - width).to_bytes(width, "little", signed=True)

    def place(offset, expected, instructions):
        index = offset - entry
        size = len(expected)
        if original[index:index + size] != expected or len(instructions) > size:
            raise ValueError(f"PM1 指令槽不匹配或长度异常，文件偏移 0x{offset:x}")
        replacement[index:index + size] = instructions.ljust(size, b"\x90")

    place(entry, bytes.fromhex("89 f0 89 fa 66 ef eb 35"), branch("e9", entry, port, 4))
    # Other ports and PM1 writes without SLP_EN take the ordinary outw path.
    place(port, nop13, bytes.fromhex("66 81 ff 04 18")
          + branch("0f 85", port + 5, output, 4) + branch("eb", port + 11, gate))
    place(gate, nop13, bytes.fromhex("89 f0 f6 c4 20")
          + branch("74", gate + 5, output) + branch("e9", gate + 7, clear, 4))
    place(output, nop13, bytes.fromhex("89 f0 89 fa 66 ef") + branch("e9", output + 6, resume, 4))
    # Invalidate the previous high byte, save the low byte, then publish the
    # high byte (which contains SLP_EN). Restore interrupt state before outw.
    place(clear, nop13, bytes.fromhex("9c fa b0 77 e6 74 30 c0 e6 75")
          + branch("eb", clear + 10, low))
    place(low, nop13, bytes.fromhex("b0 76 e6 74 89 f0 e6 75")
          + branch("e9", low + 8, high, 4))
    place(high, nop15, bytes.fromhex("b0 77 e6 74 88 e0 e6 75 9d")
          + branch("e9", high + 9, output, 4))
    if image.count(original) != 1:
        raise ValueError("PM1 原始窗口未唯一匹配")
    return original, bytes(replacement)


def add_patch(patches, name, original, replacement):
    if any(entry["Comment"] in (name, name.replace(" RTC74)", ")")) for entry in patches):
        raise ValueError("输入配置已包含补丁：" + name)
    patches.append({
        "Arch": "x86_64", "Base": "", "Comment": name, "Count": 1,
        "Enabled": False, "Find": original, "Identifier": "kernel", "Limit": 0,
        "Mask": b"", "MaxKernel": "25.6.0", "MinKernel": "25.6.0",
        "Replace": replacement, "ReplaceMask": b"", "Skip": 0,
    })


def stage(args):
    image = checked_image(args.collection)
    config = plistlib.loads(args.config.read_bytes())
    boot_args = config["NVRAM"]["Add"][NVRAM_GUID]["boot-args"]
    conflicts = CONFLICTS.intersection(token.split("=", 1)[0] for token in boot_args.split())
    if conflicts:
        raise ValueError("存在冲突的采集或干预参数：" + ", ".join(sorted(conflicts)))
    patches = config["Kernel"]["Patch"]
    changes = [(COMMENT, *wake_patch(image))]
    if args.with_pm1:
        changes.append((PM1_COMMENT, *pm1_patch(image)))
    for name, original, replacement in changes:
        add_patch(patches, name, original, replacement)
        print(f"{name}：BootKC 文件偏移 0x{image.find(original):x}，唯一匹配。")
    data = plistlib.dumps(config, sort_keys=False)
    with args.output.open("xb") as output:
        output.write(data)
    print(f"候选已生成，默认关闭：{args.output}")


def rtc_path():
    candidates = sorted(
        item / "nvmem" for item in NVRAM.glob("cmos_nvram*")
        if re.fullmatch(r"cmos_nvram\d*", item.name) and (item / "nvmem").is_file()
    )
    if len(candidates) != 1:
        raise ValueError("需要唯一的 Linux rtc_cmos cmos_nvram 接口")
    return candidates[0]


def read_record(fd, size=SIZE):
    data = os.pread(fd, size, START + SIZE - size)
    if len(data) != size:
        raise ValueError("CMOS 记录读取不完整")
    return data


def write_record(fd, data):
    # Invalidate the phase first. Only publish the phase after the payload.
    size = len(data)
    start = START + SIZE - size
    for offset, part in ((size - 1, b"\0"), (0, data[:-1]), (size - 1, data[-1:])):
        if os.pwrite(fd, part, start + offset) != len(part):
            raise ValueError("CMOS 短写入，请使用原始回执恢复")
    if read_record(fd, size) != data:
        raise ValueError("CMOS 写后验证失败，请使用原始回执恢复")


def armed_record(token):
    return token + binascii.crc_hqx(token, 0xFFFF).to_bytes(2, "big") + bytes([ARMED])


@contextmanager
def rtc_qualifier(external):
    if external is not None:
        yield external.resolve(strict=True)
        return
    if sys.platform != "linux" or os.uname().machine != "x86_64":
        raise ValueError("内置 RTC 校验需要 x86-64 Linux")
    compiler = shutil.which("cc")
    if compiler is None:
        raise ValueError("找不到 cc，请先安装 Ubuntu 的 build-essential")
    with tempfile.TemporaryDirectory(prefix="k3502za-rtc-", dir="/tmp") as directory:
        executable = Path(directory) / "rtc_qualify"
        subprocess.run(
            [compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-x", "c", "-", "-o", str(executable)],
            input=RTC_QUALIFIER_SOURCE, text=True, check=True,
        )
        yield executable


def arm(args):
    path = rtc_path()
    if args.receipt.exists():
        raise FileExistsError(f"回执已存在，请保留原文件并使用新文件名：{args.receipt}")
    # The helper checks the alternate index/data ports and restores its test byte.
    with rtc_qualifier(args.qualifier) as qualifier, path.open("r+b", buffering=0) as rtc:
        if args.qualifier is None:
            subprocess.run([str(qualifier), str(path), "--read-only-74"], check=True)
        fd = rtc.fileno()
        window = os.pread(fd, RTC_WINDOW_SIZE, RTC_WINDOW)
        if len(window) != RTC_WINDOW_SIZE:
            raise ValueError("CMOS 参考窗口读取不完整")
        pending = armed_record(secrets.token_bytes(4))
        if args.with_pm1:
            pending = b"\0\0" + pending
        end = START - RTC_WINDOW + SIZE
        original = window[end - len(pending):end]
        result = {
            "boot_id": BOOT_ID.read_text().strip(),
            "original": original.hex(),
            "original_cmos_60_7f": window.hex(),
            "pending": pending.hex(),
        }
        with args.receipt.open("x") as receipt:
            json.dump(result, receipt, indent=2)
            receipt.write("\n")
            receipt.flush()
            os.fsync(receipt.fileno())
        command = [str(qualifier), str(path)]
        if args.with_pm1:
            command.append("--with-pm1")
        subprocess.run(command, check=True)
        if os.pread(fd, RTC_WINDOW_SIZE, RTC_WINDOW) != window:
            raise ValueError("端口验证后原始字节变化，请使用原始回执恢复")
        write_record(fd, pending)
    print(f"已武装轮次 {pending[-SIZE:-3].hex()}，保存回执 {args.receipt}。")


def rtc_check(args):
    path = rtc_path()
    with rtc_qualifier(None) as qualifier:
        option = "--read-only-74" if args.port == "0x74" else "--read-only"
        subprocess.run([str(qualifier), str(path), option], check=True)


def classify(pending, observed):
    if (len(pending) not in (SIZE, PM1_SIZE)
            or pending[-SIZE:] != armed_record(pending[-SIZE:-3])
            or any(pending[:-SIZE])):
        raise ValueError("回执中的轮次校验无效")
    if observed[-SIZE:-1] != pending[-SIZE:-1]:
        return "unknown"
    return {ARMED: "armed", REACHED: "early-wake"}.get(observed[-1], "unknown")


def decode_pm1(observed, state):
    if state == "unknown":
        return {"state": "unknown"}
    value = int.from_bytes(observed[:2], "little")
    if not value & 0x2000:
        return {"state": "partial" if value else "absent", "raw": observed[:2].hex()}
    return {
        "state": "pre-outw", "port": "0x1804", "width_bits": 16,
        "value": f"0x{value:04x}", "slp_typ": (value >> 10) & 7,
    }


def inspect(args):
    receipt = json.loads(args.receipt.read_text())
    original = bytes.fromhex(receipt["original"])
    pending = bytes.fromhex(receipt["pending"])
    if len(pending) not in (SIZE, PM1_SIZE):
        raise ValueError("回执记录长度无效")
    with rtc_path().open("r+b" if args.restore else "rb", buffering=0) as rtc:
        fd = rtc.fileno()
        observed = read_record(fd, len(pending))
        state = classify(pending, observed)
        result = {
            "run": pending[-SIZE:-3].hex(), "state": state, "raw": observed.hex(),
            "boot_id": BOOT_ID.read_text().strip(),
        }
        if len(pending) == PM1_SIZE:
            result["pm1"] = decode_pm1(observed, state)
        print(json.dumps(result))
        if args.restore:
            if len(original) != len(pending):
                raise ValueError("回执中的原始字节长度无效")
            if state == "unknown" and observed != original and not args.force_restore:
                raise ValueError("现场记录与回执不符。确认属于本机与本轮后，才用 --force-restore")
            if observed != original:
                write_record(fd, original)
            print("原始 CMOS 字节已读回验证")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    command = commands.add_parser("rtc-check", help="比对 RTC 端口和内核读数，不写 CMOS 数据")
    command.add_argument("--port", choices=("0x72", "0x74"), default="0x74")
    command.set_defaults(run=rtc_check)
    command = commands.add_parser("stage", help="在指定路径生成关闭状态的候选 plist")
    command.add_argument("config", type=Path)
    command.add_argument("output", type=Path)
    command.add_argument("--collection", type=Path, default=COLLECTION)
    command.add_argument("--with-pm1", action="store_true")
    command.set_defaults(run=stage)
    command = commands.add_parser("arm", help="Linux 校验端口并武装一个新轮次")
    command.add_argument("receipt", type=Path)
    command.add_argument("--qualifier", type=Path, help="使用指定的已有 RTC 校验程序")
    command.add_argument("--with-pm1", action="store_true")
    command.set_defaults(run=arm)
    command = commands.add_parser("read", help="Linux 读回并验证轮次")
    command.add_argument("receipt", type=Path)
    command.add_argument("--restore", action="store_true")
    command.add_argument("--force-restore", action="store_true")
    command.set_defaults(run=inspect)
    args = parser.parse_args()
    try:
        args.run(args)
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"停止：{error}")


if __name__ == "__main__":
    main()
