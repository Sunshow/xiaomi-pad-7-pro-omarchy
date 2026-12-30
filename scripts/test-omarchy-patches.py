#!/usr/bin/env python3
"""Offline unit tests for scripts/apply_patches.py."""
from __future__ import annotations

import importlib.util
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

SCRIPT_PATH = Path(__file__).resolve().with_name("apply_patches.py")
SPEC = importlib.util.spec_from_file_location("apply_patches", SCRIPT_PATH)
assert SPEC is not None and SPEC.loader is not None
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)

BAR_SAMPLE = """import QtQuick

Item {
  id: root

  function isPendingRemoval(key) {
    return !!barRemoval && barRemoval.key === key
  }

  MouseArea {
    id: gestureArea
    property bool dragging: false
    property bool suppressClick: false
    property real pressedX: 0
    property real pressedY: 0
    readonly property real dragThreshold: Style.space(4)

    onPressed: function(mouse) {
      dragging = false
      suppressClick = false
      pressedX = mouse.x
      pressedY = mouse.y
    }

    onPressAndHold: function(mouse) {
      if (!gestureArea.pressed) return
      startDrag(mouse.x, mouse.y)
    }

    onPositionChanged: function(mouse) {
      if (!(mouse.buttons & Qt.LeftButton)) return
    }

    onReleased: function(mouse) {
      if (!dragging) return
    }

    onCanceled: {
      dragging = false
      suppressClick = false
      root.clearBarMove()
    }
  }

  Item {
    MouseArea {
      id: modulePointer

      property bool dragging: false
      property bool suppressClick: false

      onPressed: function(mouse) {
        dragging = false
        suppressClick = false
        pressedX = mouse.x
        pressedY = mouse.y
        hold(root.moduleClickTargetAt(slot, mouse.x, mouse.y), mouse.button)
      }

      onPositionChanged: function(mouse) {
        if (!canReorder || !(mouse.buttons & Qt.LeftButton)) return
      }

      onReleased: function(mouse) {
        var wasDragging = dragging
        hold(null)
      }

      onCanceled: {
        dragging = false
        suppressClick = false
        hold(null)
        root.clearBarDrag()
      }
    }
  }
}
"""

DOCK_SAMPLE = """PanelWindow {
  id: window

  Item {
    id: appsSlot
    mouse.onPositionChanged: function(event) {
      if (!(appsSlot.mouse.pressedButtons & Qt.LeftButton)) return
      if (!window.movingDock) {
        if (Math.hypot(event.x - appsSlot.pressPoint.x, event.y - appsSlot.pressPoint.y) < Style.space(6)) return
      }
    }
  }

  Item {
    id: appSlot
    mouse.onPositionChanged: function(event) {
      if (!(appSlot.mouse.pressedButtons & Qt.LeftButton)) return
      var point = appSlot.bodyPoint(event)
      var delta = window.vertical ? point.y - appSlot.pressPoint.y : point.x - appSlot.pressPoint.x
      // A press that wanders is a drag in the making, not a click.
      if (Math.hypot(point.x - appSlot.pressPoint.x, point.y - appSlot.pressPoint.y) > Style.space(4)) appSlot.dragged = true
      if (!window.dragging) {
        if (Math.abs(delta) < Style.space(6)) return
      }
    }
  }
}
"""

WORKSPACE_MODES_SAMPLE = """local TITLEBAR_HEIGHT = 30
local function setup()
  local cfg = {
        bar_padding = 10,
        bar_button_padding = 8,
  }
    hl.plugin.hyprbars.add_button({
      bg_color = "rgba(00000000)",
      fg_color = colors.foreground,
      size = 20,
    })
end
"""

SYSTEM_LOCK_SAMPLE = """#!/bin/bash
omarchy-shell lock lock >/dev/null
pkill -f omarchy-screensaver || true
"""

SYSTEM_SLEEP_LOCK_SAMPLE = """#!/bin/bash
case "$reply" in
    ok) exit 0 ;;
    missing-pam) report_unsecured "no lock screen is configured" "$(omarchy-i18n lock.unlockedNoLockScreen)" ;;
esac
"""

IDLE_SERVICE_SAMPLE = """QtObject {
  id: root
  property bool idledThisCycle: false
  property bool screensaverStartedThisCycle: false

  function lockSystem() {
    root.idledThisCycle = false
    root.screensaverStartedThisCycle = false
    runProcess(lockProcess, "lock", "omarchy-system-lock")
  }

  function cancelIdleCycle() {
    if (root.idledThisCycle) runProcess(wakeProcess, "wake\", \"omarchy-system-wake")

    root.idledThisCycle = false
  }

  function handleActiveSignal() {
    if (!root.idledThisCycle) return
  }

  ShellIpc {
    target: "idle"

    function toggle(): string {
      return root.setIdleEnabled(root.stayAwake)
    }
  }
}
""".replace('wake\\", \\"omarchy-system-wake', 'wake", "omarchy-system-wake')

FIXTURES = [
    ("usr/share/omarchy/shell/plugins/bar/Bar.qml", BAR_SAMPLE, MOD.patch_bar_qml),
    ("usr/share/omarchy/shell/plugins/dock/DockWindow.qml", DOCK_SAMPLE, MOD.patch_dockwindow_qml),
    ("usr/share/omarchy/default/hypr/workspace-modes.lua", WORKSPACE_MODES_SAMPLE, MOD.patch_workspace_modes_lua),
    ("usr/bin/omarchy-system-lock", SYSTEM_LOCK_SAMPLE, MOD.patch_system_lock),
    ("usr/bin/omarchy-system-sleep-lock", SYSTEM_SLEEP_LOCK_SAMPLE, MOD.patch_system_sleep_lock),
    ("usr/share/omarchy/shell/plugins/services/idle/Service.qml", IDLE_SERVICE_SAMPLE, MOD.patch_idle_service_qml),
]


class ApplyPatchesTest(unittest.TestCase):
    def test_each_patch_is_idempotent(self) -> None:
        for rel, sample, fn in FIXTURES:
            with self.subTest(target=rel):
                patched = fn(sample)
                self.assertIsNotNone(patched)
                assert patched is not None
                self.assertNotEqual(patched, sample)
                self.assertIsNone(fn(patched))

    def test_incremental_upgrades_from_earlier_patch_revisions(self) -> None:
        old_sleep_lock = """#!/bin/bash
case "$reply" in
    ok) exit 0 ;;
    missing-pam) sync_clamshell; exit 0 ;; # muyu-missing-pam-passwordless
esac
"""
        upgraded_lock = MOD.patch_system_sleep_lock(old_sleep_lock)
        self.assertIsNotNone(upgraded_lock)
        assert upgraded_lock is not None
        self.assertIn("muyu-missing-pam-dpms-off", upgraded_lock)
        self.assertIsNone(MOD.patch_system_sleep_lock(upgraded_lock))

        # Round 1 Service.qml had dpmsWakePending without rearm().
        round1_idle = IDLE_SERVICE_SAMPLE.replace(
            "  property bool screensaverStartedThisCycle: false",
            "  property bool screensaverStartedThisCycle: false\n  property bool dpmsWakePending: false",
        )
        upgraded_idle = MOD.patch_idle_service_qml(round1_idle)
        self.assertIsNotNone(upgraded_idle)
        assert upgraded_idle is not None
        self.assertIn("function rearm(): string", upgraded_idle)
        self.assertIsNone(MOD.patch_idle_service_qml(upgraded_idle))

    def test_main_check_apply_backup_and_recheck(self) -> None:
        with tempfile.TemporaryDirectory(prefix="muyu-patch-test-") as tmp:
            root = Path(tmp) / "fs"
            backups = Path(tmp) / "backups"
            targets = []
            for rel, sample, fn in FIXTURES:
                dest = root / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(sample, encoding="utf-8")
                targets.append((dest, fn))

            with (
                mock.patch.object(MOD, "TARGETS", targets),
                mock.patch.object(MOD, "BACKUP_ROOT", backups),
                mock.patch.object(MOD, "pkg_version_tag", return_value="omarchy-4.6.3-1"),
                mock.patch("os.chown"),
            ):
                with mock.patch.object(sys, "argv", ["apply_patches.py", "--check"]), mock.patch("sys.stdout", new=io.StringIO()):
                    self.assertEqual(MOD.main(), 1)

                with mock.patch.object(sys, "argv", ["apply_patches.py"]), mock.patch("sys.stdout", new=io.StringIO()) as out1:
                    self.assertEqual(MOD.main(), 0)
                    self.assertIn("changed=6 already_ok=0 warnings=0", out1.getvalue())

                for rel, sample, _ in FIXTURES:
                    backup_copy = backups / "omarchy-4.6.3-1" / (root / rel).relative_to("/")
                    self.assertTrue(backup_copy.is_file(), rel)
                    self.assertEqual(backup_copy.read_text(encoding="utf-8"), sample)

                with mock.patch.object(sys, "argv", ["apply_patches.py", "--check"]), mock.patch("sys.stdout", new=io.StringIO()) as out2:
                    self.assertEqual(MOD.main(), 0)
                    self.assertIn("changed=0 already_ok=6 warnings=0", out2.getvalue())

    def test_anchor_mismatch_leaves_file_untouched_and_does_not_fail_hook(self) -> None:
        with tempfile.TemporaryDirectory(prefix="muyu-mismatch-") as tmp:
            bad = Path(tmp) / "Bar.qml"
            original = "Item { id: refactoredUpstream }\n"
            bad.write_text(original, encoding="utf-8")
            with (
                mock.patch.object(MOD, "TARGETS", [(bad, MOD.patch_bar_qml)]),
                mock.patch.object(MOD, "BACKUP_ROOT", Path(tmp) / "backups"),
                mock.patch.object(MOD, "pkg_version_tag", return_value="omarchy-9.0.0-1"),
                mock.patch("os.chown"),
            ):
                with (
                    mock.patch.object(sys, "argv", ["apply_patches.py"]),
                    mock.patch("sys.stdout", new=io.StringIO()) as out,
                    mock.patch("sys.stderr", new=io.StringIO()) as err,
                ):
                    self.assertEqual(MOD.main(), 0)
                    self.assertIn("warnings=1", out.getvalue())
                    self.assertIn("anchor mismatch", err.getvalue())
                self.assertEqual(bad.read_text(encoding="utf-8"), original)

                with (
                    mock.patch.object(sys, "argv", ["apply_patches.py", "--check"]),
                    mock.patch("sys.stdout", new=io.StringIO()),
                    mock.patch("sys.stderr", new=io.StringIO()),
                ):
                    self.assertEqual(MOD.main(), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
