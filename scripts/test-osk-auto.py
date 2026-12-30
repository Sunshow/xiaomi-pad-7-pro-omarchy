#!/usr/bin/env python3
"""Offline unit tests for scripts/muyu-osk-auto."""
from __future__ import annotations

from importlib.machinery import SourceFileLoader
import importlib.util
from pathlib import Path
import tempfile
import unittest

SCRIPT_PATH = Path(__file__).resolve().with_name("muyu-osk-auto")
LOADER = SourceFileLoader("muyu_osk_auto", str(SCRIPT_PATH))
SPEC = importlib.util.spec_from_loader("muyu_osk_auto", LOADER)
assert SPEC is not None and SPEC.loader is not None
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)

# Real sysfs /sys/class/input/event*/device/capabilities/key values captured on
# Xiaomi Pad 7 Pro (aarch64 Linux 7.4).
TABLET_BUILTINS = {
    "event0": ("pmic_pwrkey", "10000000000000 0"),
    "event1": ("pmic_resin", "4000000000000 0"),
    "event2": ("Novatek NT36532 Touchscreen", "400 0 0 0 0 0"),
    "event3": ("Novatek NT36532 Stylus", "1e01 0 0 0 0 0"),
    "event4": ("gpio-keys", "8000000000000 0"),
    "event5": (
        "Xiaomi-Pad-7-Pro Headset Jack",
        "40 0 0 0 0 30 400000000 0 c000000000000 0",
    ),
    "event6": ("Xiaomi-Pad-7-Pro DP0 Jack", "0"),
}

XIAOMI_KEYBOARD_KEY_CAP = (
    "3f00733fff 0 0 483ffff17aff32d bfd4444600000000 1 "
    "130ff38b17d007 ffe77bfad9415fff ffbeffdfffefffff fffffffffffffffe"
)
XIAOMI_TOUCHPAD_KEY_CAP = "e520 10000 0 0 0 0"


def populate_sysfs(root: Path, devices: dict[str, tuple[str, str]]) -> None:
    for event_name, (dev_name, key_cap) in devices.items():
        cap_dir = root / "class" / "input" / event_name / "device" / "capabilities"
        cap_dir.mkdir(parents=True, exist_ok=True)
        (cap_dir / "key").write_text(key_cap + "\n", encoding="utf-8")
        (cap_dir.parent / "name").write_text(dev_name + "\n", encoding="utf-8")


class MuyuOskAutoTests(unittest.TestCase):
    def test_builtin_devices_do_not_count_as_external_keyboard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            populate_sysfs(root, TABLET_BUILTINS)
            self.assertEqual(MOD.external_keyboard_devices(sysfs=str(root)), [])
            self.assertFalse(MOD.external_keyboard_present(sysfs=str(root)))

    def test_xiaomi_magnetic_keyboard_multiword_bitmap_detected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            devices = dict(TABLET_BUILTINS)
            devices["event7"] = ("Xiaomi Keyboard", XIAOMI_KEYBOARD_KEY_CAP)
            devices["event8"] = ("Xiaomi Touchpad", XIAOMI_TOUCHPAD_KEY_CAP)
            populate_sysfs(root, devices)
            self.assertEqual(
                MOD.external_keyboard_devices(sysfs=str(root)),
                ["Xiaomi Keyboard"],
            )
            self.assertTrue(MOD.external_keyboard_present(sysfs=str(root)))

    def test_touchpad_alone_is_not_external_keyboard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            devices = dict(TABLET_BUILTINS)
            devices["event8"] = ("Xiaomi Touchpad", XIAOMI_TOUCHPAD_KEY_CAP)
            populate_sysfs(root, devices)
            self.assertFalse(MOD.external_keyboard_present(sysfs=str(root)))

    def test_32bit_word_format_is_supported(self) -> None:
        raw_32 = "10000 ffffffff fffffffe"
        bitmap = MOD.parse_key_bitmap(raw_32, word_bits=32)
        self.assertEqual(bitmap & MOD.REQUIRED_KEY_MASK, MOD.REQUIRED_KEY_MASK)

    def test_malformed_key_bitmap_ignored(self) -> None:
        self.assertEqual(MOD.parse_key_bitmap(""), 0)
        self.assertEqual(MOD.parse_key_bitmap("not-hex 0"), 0)

    def test_controller_suppresses_auto_show_with_physical_keyboard(self) -> None:
        ctrl = MOD.OskAutoController(None, ["Xiaomi Keyboard"])
        self.assertIsNone(ctrl.step(("ic1", "foot"), ["Xiaomi Keyboard"]))
        self.assertIsNone(ctrl.step(("ic1", "foot"), ["Xiaomi Keyboard"]))
        self.assertEqual(ctrl.last_focus, ("ic1", "foot"))

    def test_controller_attach_hides_and_detach_restores_on_focused_input(self) -> None:
        ctrl = MOD.OskAutoController(None, [])
        # Focus gained without physical keyboard -> show OSK after 2 ticks.
        self.assertIsNone(ctrl.step(("ic1", "foot"), []))
        self.assertIs(ctrl.step(("ic1", "foot"), []), True)

        # Attach Xiaomi Keyboard -> hide OSK after 2 ticks.
        self.assertIsNone(ctrl.step(("ic1", "foot"), ["Xiaomi Keyboard"]))
        self.assertIs(ctrl.step(("ic1", "foot"), ["Xiaomi Keyboard"]), False)

        # Detach Xiaomi Keyboard while input stays focused -> show OSK after 4 ticks.
        self.assertIsNone(ctrl.step(("ic1", "foot"), []))
        self.assertIsNone(ctrl.step(("ic1", "foot"), []))
        self.assertIsNone(ctrl.step(("ic1", "foot"), []))
        self.assertIs(ctrl.step(("ic1", "foot"), []), True)

    def test_controller_prevents_flash_when_keyboard_appears_during_focus_gain(self) -> None:
        ctrl = MOD.OskAutoController(None, [])
        self.assertIsNone(ctrl.step(("ic1", "foot"), []))
        # Physical keyboard appears on tick 2 right as focus finishes debouncing.
        self.assertIsNone(ctrl.step(("ic1", "foot"), ["Xiaomi Keyboard"]))


if __name__ == "__main__":
    unittest.main()
