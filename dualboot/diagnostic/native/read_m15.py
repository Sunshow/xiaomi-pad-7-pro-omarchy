# SPDX-License-Identifier: MIT
"""Offline comparison of a single #M15 console transcription to the pinned Image."""
import argparse
import hashlib
from pathlib import Path
import re
import struct
import sys

IMAGE_SHA = "e8efa66f95fa5915ed8afa80e98451b47fe79e919c2798510b70bf2ebb2603b8"
ENTRY = 0x40391C
FUNCTION = "kernfs_next_descendant_post"
CALLER = "kernfs_activate+0x54/0x78"
SYSCTL = "__register_sysctl_table"
SYSCTL_ENTRY = 0x3FF848
TARGETS = {FUNCTION: (ENTRY, 0xC8), SYSCTL: (SYSCTL_ENTRY, 0x7FC)}
MEM_SIZE = 0x3E30000  # _end - _text, including BSS
SAMPLE = re.compile(
    r"M15 ([TX])([0-3]) kernfs mismatch=([0-9a-f]) base=([0-9a-f]{1,16}) "
    r"words=([0-9a-f]{8}(?: [0-9a-f]{8}){3})"
)
WORD = r"(?:[0-9a-f]{8}|\?{8})"
CODE = re.compile(rf"((?:{WORD} ){{4}})\(({WORD})\)")


def read_image(path):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != IMAGE_SHA:
        raise ValueError("需要原始 #M15 Image，文件摘要不匹配")
    return data


def words(image, start, count):
    return [f"{v:08x}" for v in struct.unpack_from(f"<{count}I", image, start)]


def parse(text):
    samples, fault = [], {}
    for raw in text.splitlines():
        line = re.sub(r"^\[\s*[\d.]+\]\s*", "", raw.strip())
        if re.search(r"\bM(?!15\b)\d+\s+[TX]\d\b|#M(?!15\b)\d+\b", line):
            raise ValueError("出现其他构建号，请只提供同一次 #M15 的记录")
        if re.match(r"M15\s+[TX]", line) or "kernfs mismatch=" in line:
            sample = SAMPLE.fullmatch(line)
            if not sample:
                raise ValueError("采样行不完整，请复核原帧")
            if fault:
                raise ValueError("异常后又有采样，请按同次启动的时间顺序整理")
            samples.append(sample.groups())
        for key, pattern in (
            ("esr", r"^Internal error: Oops - Undefined instruction: ([0-9a-fA-F]{16})\s+\[#\d+\]"),
            ("pc", r"^pc\s*:\s*(.*)"),
            ("lr", r"^lr\s*:\s*(.*)"),
            ("code", r"^Code:\s*(.*)"),
            ("esr", r"\bESR\s+(0x[0-9a-fA-F]{8,16})\b"),
        ):
            match = re.search(pattern, line)
            if match:
                if key in fault:
                    raise ValueError(f"重复的 {key} 行，请分开记录不同异常")
                fault[key] = match[1]
    return samples, fault


def compare_samples(image, samples, qemu):
    expected = words(image, ENTRY, 4)
    tags, base, last = [], None, None
    for kind, number, mask, address, fields in samples:
        seq = int(number)
        if tags and (tags[-1][0] == "X" or seq <= int(tags[-1][1])):
            raise ValueError("采样重复、逆序或在 X 之后仍有采样")
        if base is not None and base != int(address, 16):
            raise ValueError("同一次启动中的 base 不一致")
        base = int(address, 16)
        if base % 0x200000 or base + MEM_SIZE > 1 << 64:
            raise ValueError("物理起点超界或没有按 2 MiB 对齐，请核实原帧")
        last = fields.split()
        diff = sum(1 << i for i in range(4) if expected[i] != last[i])
        if int(mask, 16) != diff or (kind == "X") != bool(diff):
            raise ValueError("阶段、差异掩码和四个字不一致，请核实原帧")
        tags.append(kind + number)

    if not tags:
        return ["没有完整的 #M15 采样行，不能判断经过了哪些阶段"], base, last

    result = ["可见阶段 " + " → ".join(tags)]
    if len(tags) != int(tags[-1][1]) + 1:
        result.append("前序记录有缺失，不能推断未拍到的读数")
    lo, hi = (0x40000000, 0x100000000) if qemu else (0xB1000000, 0xC8000000)
    if not lo <= base <= hi - MEM_SIZE:
        raise ValueError("Image 范围与所选平台的静态布局不符，请复核平台及 base")
    result.append(f"按 base 推算的 kernfs 函数入口为 {base + ENTRY:#x}")
    if tags[-1][0] == "X":
        for i, (want, got) in enumerate(zip(expected, last)):
            if got != want:
                result.append(f"函数 +{i*4:#x} 的采样为 {got}，镜像为 {want}")
    elif tags[-1] == "T3":
        result.append("已越过 vfs_caches_init，仍需核实新会话的内核身份")
    else:
        result.append("可见采样的四个字与镜像相同，后续阶段未见完整采样")
    return result, base, last


def compare_fault(image, fault, base, last):
    if not fault:
        return []
    result = []
    if "esr" in fault:
        esr = int(fault["esr"], 16)
        ec = (esr >> 26) & 63
        kind = {0x19: "SVE", 0: "未知原因，符合未定义指令异常"}.get(ec)
        result.append(f"ESR {esr:#x}，EC {ec:#x}" + (f"（{kind}）" if kind else ""))
    pc = fault.get("pc", "")
    name = pc.partition("+")[0]
    if name not in TARGETS:
        return result + ["缺少目标函数的 pc，无法把 Code 对应到该函数"]
    start, size = TARGETS[name]
    match = re.fullmatch(rf"{name}\+0x([0-9a-f]+)/{size:#x}", pc)
    if not match or int(match[1], 16) not in range(0, size, 4):
        raise ValueError("pc 偏移、对齐或函数长度与 #M15 不符")
    offset = int(match[1], 16)
    where = start + offset
    result.append(f"异常位置为 {pc}，Image 偏移 {where:#x}")
    if base is not None:
        result.append(f"按 base 推算的异常位置为 {base + where:#x}")
    if name == SYSCTL:
        if last:
            result.append("kernfs 采样未覆盖 sysctl，无法确定该位置何时出现差异")
        if fault.get("lr") == SYSCTL + "+0x58/0x7fc":
            result.append("lr 与该函数内 +0x54 的 BL 返回位置相符")
        else:
            result.append("lr 缺失或与该次 sysctl 观察不同")
    elif fault.get("lr") == CALLER:
        result.append("lr 与 kernfs_activate 的直接调用位置相符")
    else:
        result.append("lr 缺失或与原调用位置不同，不能认定是同一调用路径")
    if "code" not in fault:
        return result + ["缺少 Code，不能判定异常时的指令读数"]
    match = CODE.fullmatch(fault["code"])
    if not match:
        raise ValueError("Code 应包含前四个字和括号内的一个字")
    actual = match[1].split() + [match[2]]
    expected = words(image, where - 16, 5)
    # sysctl has repeated four-word windows. Never disambiguate by guessing.
    # A conflicting offset can also be caused by real code changes. Never
    # infer a replacement PC or turn a misread offset into changed bytes.
    if actual[:4] != expected[:4] and "????????" not in actual[:4]:
        others = [i for i in range(0, size, 4)
                  if words(image, start + i - 16, 4) == actual[:4]]
        if others:
            places = "、".join(f"+{i:#x}" for i in others)
            result.append(f"Code 前四个字对应函数 {places}，与 pc 偏移冲突。"
                          "请复核同一帧，暂不判断指令是否变化")
            return result
    result.append(f"镜像在 pc 的字为 {expected[-1]}，异常时回读为 {actual[-1]}")
    for i, (want, got) in enumerate(zip(expected, actual)):
        pos = where - 16 + 4 * i
        if got == "????????":
            result.append(f"Image +{pos:#x} 未读到，不能比较")
        elif got != want:
            result.append(f"Image +{pos:#x} 回读 {got} 与构建值 {want} 不同")
        if last and ENTRY <= pos < ENTRY + 16 and got != "????????":
            sampled = last[(pos - ENTRY) // 4]
            if sampled != got:
                result.append(f"同一地址上次采样为 {sampled}，本次回读为 {got}")
    if actual == expected:
        result.append("五个回读字与镜像相同，不能据此确定 CPU 实际取到的指令")
    return result


def report(image, text, qemu=False):
    samples, fault = parse(text)
    if not samples and not re.search(r"\bM15\b", text):
        raise ValueError("未见 #M15 构建标记或采样行，请先确认本次启动版本")
    lines, base, last = compare_samples(image, samples, qemu)
    lines.extend(compare_fault(image, fault, base, last))
    if "Kernel panic" in text:
        lines.append("记录包含内核 panic")
    return lines


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("image", type=Path, help="original #M15 Image")
    cli.add_argument("transcript", type=Path, help="one boot, chronological UTF-8 text")
    cli.add_argument("--qemu", action="store_true", help="use the 3 GiB virt memory layout")
    args = cli.parse_args()
    try:
        rows = report(read_image(args.image), args.transcript.read_text(encoding="utf-8"),
                      args.qemu)
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
    print("QEMU 对照" if args.qemu else "按 muyu 静态布局核对")
    print(*rows, sep="\n")


if __name__ == "__main__":
    main()
