# SPDX-License-Identifier: MIT
"""Test text-only console evidence. No tablet connection or boot image output."""
import struct
import unittest
from pathlib import Path

import read_m15 as reader

WORDS = "d503233f a9be7bfd 910003fd a90153f3"
ROW = "M15 T0 kernfs mismatch=0 base=b1000000 words=" + WORDS
BAD = ROW.replace("T0", "X0").replace("mismatch=0", "mismatch=1").replace(
    "d503233f", "2518e3e0")
PC = "pc : kernfs_next_descendant_post+0x0/0xc8"
LR = "lr : kernfs_activate+0x54/0x78"
FIRST = "Code: 52800000 a8c37bfd d50323bf d65f03c0 (d503233f)"
SYS_PC = "pc : __register_sysctl_table+0x350/0x7fc"
SYS_LR = "lr : __register_sysctl_table+0x58/0x7fc"
OOPS = "Internal error: Oops - Undefined instruction: 0000000002000000 [#1] SMP"
SYS_CODE = "Code: 01000000 02000000 02000000 02000000 (02000000)"


class TraceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = bytearray(reader.ENTRY + 0xc8)
        struct.pack_into("<5I", cls.image, reader.SYSCTL_ENTRY + 0x340,
                         0x2a0003e3, 0xf9400f62, 0xeb16005f, 0x54000c20, 0xeb19005f)
        values = "52800000 a8c37bfd d50323bf d65f03c0 " + WORDS + " aa0103f3"
        struct.pack_into("<9I", cls.image, reader.ENTRY - 16,
                         *(int(v, 16) for v in values.split()))

    def output(self, *lines, qemu=False):
        return "\n".join(reader.report(self.image, "\n".join(lines), qemu))

    def test_sysctl_fault(self):
        text = self.output(ROW.replace("b1000000", "bb800000"), OOPS, SYS_PC, SYS_LR, SYS_CODE)
        for token in ("0x3ffb98", "0xbbbffb98", "未覆盖 sysctl", "ESR 0x2000000",
                      "EC 0x0", "lr 与", "回读 02000000 与构建值 eb19005f 不同"):
            self.assertIn(token, text)
        self.assertEqual(text.count("与构建值"), 5)
        self.assertNotIn("同一地址上次采样", text)

    def test_sysctl_no_sample(self):
        text = self.output("#M15", SYS_PC, SYS_CODE)
        self.assertIn("lr 缺失", text)
        self.assertNotIn("按 base", text)

    def test_sysctl_conflicting_context(self):
        text = self.output(ROW, SYS_PC, "Code: 00000000 00000000 00000000 00000000 (????????)")
        self.assertIn("偏移冲突", text)
        self.assertNotIn("与构建值", text)

    def test_sysctl_bounds_and_mixed(self):
        for lines in ((OOPS, "ESR 0x66000000"), (SYS_PC, PC),
                      (SYS_PC.replace("350", "351"),), (SYS_PC.replace("350", "7fc"),),
                      (SYS_PC.replace("/0x7fc", "/0xc8"),)):
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                self.output(ROW, *lines)

    def test_four_stages(self):
        text = self.output(*(ROW.replace("T0", "T%d" % i) for i in range(4)))
        self.assertIn("T0 → T1 → T2 → T3", text)
        self.assertIn("仍需核实", text)

    def test_partial(self):
        text = self.output("[    0.000000] " + ROW.replace("T0", "T2"), PC)
        self.assertIn("缺失", text)
        self.assertIn("缺少 Code", text)
        self.assertIn("lr 缺失", text)

    def test_x_masks(self):
        for mask in range(1, 16):
            fields = [("00000000" if mask & 1 << i else v)
                      for i, v in enumerate(WORDS.split())]
            s = ROW.replace("T0", "X0").replace("mismatch=0", f"mismatch={mask:x}")
            text = self.output(s.replace(WORDS, " ".join(fields)))
            self.assertEqual(text.count("的采样为"), bin(mask).count("1"))

    def test_pc_at_entry(self):
        text = self.output(ROW, "ESR 0x66000000", PC, LR, FIRST)
        for token in ("0xb140391c", "0x40391c", "SVE", "五个回读字与镜像相同"):
            self.assertIn(token, text)
        self.assertNotIn("与构建值", text)

    def test_different_after_sample(self):
        text = self.output(ROW, PC, LR, FIRST.replace("(d503233f)", "(2518e3e0)"))
        self.assertIn("同一地址上次采样为 d503233f", text)
        self.assertIn("0x40391c 回读 2518e3e0", text)

    def test_fifth_not_sampled(self):
        text = self.output(ROW, PC.replace("+0x0", "+0x10"), LR,
                           f"Code: {WORDS} (2518e3e0)")
        self.assertIn("0x40392c 回读 2518e3e0 与构建值 aa0103f3 不同", text)
        self.assertNotIn("同一地址上次采样", text)

    def test_indeterminate_code(self):
        text = self.output(ROW, PC, LR, FIRST.replace("(d503233f)", "(????????)"))
        self.assertIn("未读到", text)
        self.assertNotIn("五个回读字与镜像相同", text)

    def test_other_failure(self):
        text = self.output("#M15", "pc : other+0x0/0xc8", FIRST, "Kernel panic")
        self.assertIn("缺少目标函数", text)
        self.assertIn("panic", text)
        self.assertNotIn("五个回读字", text)

    def test_bad_or_mixed_capture(self):
        for lines in ((ROW, ROW), (ROW.replace("T0", "T2"), ROW),
                      (ROW, "#M13 PREEMPT"), (ROW, "M14 T1"),
                      (ROW[:-1],), (ROW.replace("T0", "X0"),),
                      (BAD.replace("mismatch=1", "mismatch=2"),),
                      (BAD, ROW.replace("T0", "T1")), (ROW, FIRST, FIRST),
                      (ROW, PC, FIRST[:-1]), (ROW, PC, PC), (PC, ROW),
                      (ROW, PC.replace("+0x0", "+0xc8")),
                      (ROW, PC.replace("+0x0", "+0x1")),
                      (ROW, PC.replace("/0xc8", "/0x88")),
                      (ROW, ROW.replace("T0", "T1").replace("b1", "b2"))):
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                self.output(*lines)

    def test_layout(self):
        for i in range(153):
            base = 0xb1000000 + (i << 21)
            text = self.output(ROW.replace("b1000000", f"{base:x}"))
            self.assertIn(hex(base + reader.ENTRY), text)
        for s in ("b0e00000", "b1001000", "c4200000", "f0800000"):
            with self.subTest(base=s), self.assertRaises(ValueError):
                self.output(ROW.replace("b1000000", s))
        self.assertIn("0xf0c0391c", self.output(ROW.replace("b1000000", "f0800000"),
                                               qemu=True))

    def test_offset_conflict(self):
        for off, context in ((8, FIRST), (0, "Code: d50323bf d65f03c0 d503233f a9be7bfd (????????)")):
            message = self.output(ROW, PC.replace("+0x0", f"+{off:#x}"), LR, context)
            self.assertIn("偏移冲突", message)
            self.assertNotIn("与构建值", message)

    def test_missing_build(self):
        with self.assertRaises(ValueError):
            self.output(PC, LR, FIRST)

    def test_wrong_image(self):
        with self.assertRaises(ValueError):
            reader.read_image(Path(__file__))


if __name__ == "__main__":
    unittest.main()
