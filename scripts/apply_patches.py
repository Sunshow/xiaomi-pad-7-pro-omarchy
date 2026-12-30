#!/usr/bin/python3 -I
"""Idempotent structural adaptations for Omarchy on Xiaomi Pad 7 Pro (muyu).

Automatically re-applied after `omarchy` / `omarchy-settings` upgrades via
/etc/pacman.d/hooks/85-muyu-omarchy-patches.hook.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

BACKUP_ROOT = Path("/var/lib/muyu-omarchy/backups")


def pkg_version_tag() -> str:
    parts = []
    for pkg in ("omarchy", "omarchy-settings"):
        res = subprocess.run(
            ["/usr/bin/pacman", "-Q", pkg],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0 and res.stdout.strip():
            parts.append(res.stdout.strip().replace(" ", "-"))
    return "_".join(parts) or "unknown"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise ValueError(f"anchor mismatch for {label} (found {count})")
    return text.replace(old, new, 1)


def patch_bar_qml(text: str) -> str | None:
    if "isTouchMouseEvent" in text:
        return None

    text = replace_once(
        text,
        "  function isPendingRemoval(key) {\n    return !!barRemoval && barRemoval.key === key\n  }",
        "  function isPendingRemoval(key) {\n    return !!barRemoval && barRemoval.key === key\n  }\n\n"
        "  // Touchscreens synthesize mouse events for MouseArea; keep those for taps\n"
        "  // and ignore them for whole-bar movement and widget reordering/removal.\n"
        "  function isTouchMouseEvent(mouse) {\n"
        "    return !!mouse && (mouse.source === Qt.MouseEventSynthesizedByQt || mouse.source === Qt.MouseEventSynthesizedBySystem)\n"
        "  }",
        "Bar.qml:isTouchMouseEvent",
    )

    cga_old = (
        "    property bool dragging: false\n"
        "    property bool suppressClick: false\n"
        "    property real pressedX: 0\n"
        "    property real pressedY: 0\n"
        "    readonly property real dragThreshold: Style.space(4)"
    )
    cga_new = (
        "    property bool dragging: false\n"
        "    property bool suppressClick: false\n"
        "    property bool touchPress: false\n"
        "    property real pressedX: 0\n"
        "    property real pressedY: 0\n"
        "    readonly property real dragThreshold: Style.space(4)"
    )
    text = replace_once(text, cga_old, cga_new, "Bar.qml:cga_props")

    text = replace_once(
        text,
        "    onPressed: function(mouse) {\n"
        "      dragging = false\n"
        "      suppressClick = false\n"
        "      pressedX = mouse.x\n"
        "      pressedY = mouse.y\n"
        "    }",
        "    onPressed: function(mouse) {\n"
        "      dragging = false\n"
        "      suppressClick = false\n"
        "      touchPress = root.isTouchMouseEvent(mouse)\n"
        "      pressedX = mouse.x\n"
        "      pressedY = mouse.y\n"
        "    }",
        "Bar.qml:cga_pressed",
    )

    text = replace_once(
        text,
        "      if (!gestureArea.pressed) return\n      startDrag(mouse.x, mouse.y)",
        "      if (!gestureArea.pressed || touchPress) return\n      startDrag(mouse.x, mouse.y)",
        "Bar.qml:cga_hold",
    )

    text = replace_once(
        text,
        "    onPositionChanged: function(mouse) {\n      if (!(mouse.buttons & Qt.LeftButton)) return",
        "    onPositionChanged: function(mouse) {\n      if (touchPress || root.isTouchMouseEvent(mouse) || !(mouse.buttons & Qt.LeftButton)) return",
        "Bar.qml:cga_pos",
    )

    text = replace_once(
        text,
        "    onReleased: function(mouse) {\n      if (!dragging) return",
        "    onReleased: function(mouse) {\n      touchPress = false\n      if (!dragging) return",
        "Bar.qml:cga_released",
    )

    text = replace_once(
        text,
        "    onCanceled: {\n      dragging = false\n      suppressClick = false\n      root.clearBarMove()\n    }",
        "    onCanceled: {\n      dragging = false\n      suppressClick = false\n      touchPress = false\n      root.clearBarMove()\n    }",
        "Bar.qml:cga_canceled",
    )

    text = replace_once(
        text,
        "    MouseArea {\n      id: modulePointer\n\n      property bool dragging: false\n      property bool suppressClick: false",
        "    MouseArea {\n      id: modulePointer\n\n      property bool dragging: false\n      property bool suppressClick: false\n      property bool touchPress: false",
        "Bar.qml:mp_props",
    )

    text = replace_once(
        text,
        "        dragging = false\n        suppressClick = false\n        pressedX = mouse.x\n        pressedY = mouse.y\n        hold(root.moduleClickTargetAt(slot, mouse.x, mouse.y), mouse.button)",
        "        dragging = false\n        suppressClick = false\n        touchPress = root.isTouchMouseEvent(mouse)\n        pressedX = mouse.x\n        pressedY = mouse.y\n        hold(root.moduleClickTargetAt(slot, mouse.x, mouse.y), mouse.button)",
        "Bar.qml:mp_pressed",
    )

    text = replace_once(
        text,
        "      onPositionChanged: function(mouse) {\n        if (!canReorder || !(mouse.buttons & Qt.LeftButton)) return",
        "      onPositionChanged: function(mouse) {\n        if (!canReorder || touchPress || root.isTouchMouseEvent(mouse) || !(mouse.buttons & Qt.LeftButton)) return",
        "Bar.qml:mp_pos",
    )

    text = replace_once(
        text,
        "      onReleased: function(mouse) {\n        var wasDragging = dragging\n        hold(null)",
        "      onReleased: function(mouse) {\n        var wasDragging = dragging\n        touchPress = false\n        hold(null)",
        "Bar.qml:mp_released",
    )

    text = replace_once(
        text,
        "      onCanceled: {\n        dragging = false\n        suppressClick = false\n        hold(null)\n        root.clearBarDrag()\n      }",
        "      onCanceled: {\n        dragging = false\n        suppressClick = false\n        touchPress = false\n        hold(null)\n        root.clearBarDrag()\n      }",
        "Bar.qml:mp_canceled",
    )

    return text


def patch_dockwindow_qml(text: str) -> str | None:
    if "isTouchMouseEvent" in text:
        return None

    text = replace_once(
        text,
        "PanelWindow {\n  id: window\n",
        "PanelWindow {\n  id: window\n\n"
        "  // Touchscreens synthesize mouse events for MouseArea; keep those for taps\n"
        "  // and ignore them for moving the dock or reordering its icons.\n"
        "  function isTouchMouseEvent(event) {\n"
        "    return !!event && (event.source === Qt.MouseEventSynthesizedByQt || event.source === Qt.MouseEventSynthesizedBySystem)\n"
        "  }\n\n",
        "DockWindow.qml:helper",
    )

    text = replace_once(
        text,
        "    mouse.onPositionChanged: function(event) {\n"
        "      if (!(appsSlot.mouse.pressedButtons & Qt.LeftButton)) return\n"
        "      if (!window.movingDock) {\n"
        "        if (Math.hypot(event.x - appsSlot.pressPoint.x, event.y - appsSlot.pressPoint.y) < Style.space(6)) return",
        "    mouse.onPositionChanged: function(event) {\n"
        "      if (window.isTouchMouseEvent(event)) return\n"
        "      if (!(appsSlot.mouse.pressedButtons & Qt.LeftButton)) return\n"
        "      if (!window.movingDock) {\n"
        "        if (Math.hypot(event.x - appsSlot.pressPoint.x, event.y - appsSlot.pressPoint.y) < Style.space(12)) return",
        "DockWindow.qml:appsSlot",
    )

    text = replace_once(
        text,
        "    mouse.onPositionChanged: function(event) {\n"
        "      if (!(appSlot.mouse.pressedButtons & Qt.LeftButton)) return\n"
        "      var point = appSlot.bodyPoint(event)\n"
        "      var delta = window.vertical ? point.y - appSlot.pressPoint.y : point.x - appSlot.pressPoint.x\n"
        "      // A press that wanders is a drag in the making, not a click.\n"
        "      if (Math.hypot(point.x - appSlot.pressPoint.x, point.y - appSlot.pressPoint.y) > Style.space(4)) appSlot.dragged = true\n"
        "      if (!window.dragging) {\n"
        "        if (Math.abs(delta) < Style.space(6)) return",
        "    mouse.onPositionChanged: function(event) {\n"
        "      if (window.isTouchMouseEvent(event)) return\n"
        "      if (!(appSlot.mouse.pressedButtons & Qt.LeftButton)) return\n"
        "      var point = appSlot.bodyPoint(event)\n"
        "      var delta = window.vertical ? point.y - appSlot.pressPoint.y : point.x - appSlot.pressPoint.x\n"
        "      // A press that wanders is a drag in the making, not a click.\n"
        "      if (Math.hypot(point.x - appSlot.pressPoint.x, point.y - appSlot.pressPoint.y) > Style.space(12)) appSlot.dragged = true\n"
        "      if (!window.dragging) {\n"
        "        if (Math.abs(delta) < Style.space(12)) return",
        "DockWindow.qml:appSlot",
    )

    return text


def patch_workspace_modes_lua(text: str) -> str | None:
    if "local TITLEBAR_HEIGHT = 36" in text and "bar_button_padding = 12," in text:
        return None

    text = replace_once(
        text,
        "local TITLEBAR_HEIGHT = 30",
        "local TITLEBAR_HEIGHT = 36",
        "workspace-modes.lua:height",
    )
    text = replace_once(
        text,
        "        bar_padding = 10,\n        bar_button_padding = 8,",
        "        bar_padding = 10,\n        bar_button_padding = 12,",
        "workspace-modes.lua:padding",
    )
    text = replace_once(
        text,
        "    hl.plugin.hyprbars.add_button({\n      bg_color = \"rgba(00000000)\",\n      fg_color = colors.foreground,\n      size = 20,",
        "    hl.plugin.hyprbars.add_button({\n      bg_color = \"rgba(00000000)\",\n      fg_color = colors.foreground,\n      size = 28,",
        "workspace-modes.lua:btn_size",
    )
    return text


def patch_system_lock(text: str) -> str | None:
    if "muyu-dpms-fallback" in text:
        return None

    text = replace_once(
        text,
        "omarchy-shell lock lock >/dev/null",
        "lock_reply=$(omarchy-shell lock lock 2>/dev/null || true)",
        "omarchy-system-lock:reply",
    )
    text = text.rstrip("\n") + (
        "\n\n# muyu-dpms-fallback: On a touch-only tablet without PAM lock configured,\n"
        "# turn display DPMS off after stopping screensaver instead of returning to a lit desktop.\n"
        "if [[ ${lock_reply:-} == \"missing-pam\" ]]; then\n"
        "  omarchy-brightness-display off >/dev/null 2>&1 || true\n"
        "fi\n"
    )
    return text


def patch_system_sleep_lock(text: str) -> str | None:
    if "muyu-missing-pam-dpms-off" in text:
        return None

    if "    missing-pam) sync_clamshell; exit 0 ;; # muyu-missing-pam-passwordless" in text:
        return replace_once(
            text,
            "    missing-pam) sync_clamshell; exit 0 ;; # muyu-missing-pam-passwordless",
            "    missing-pam) omarchy-brightness-display off >/dev/null 2>&1 || true; sync_clamshell; exit 0 ;; # muyu-missing-pam-dpms-off",
            "omarchy-system-sleep-lock:upgrade-dpms-off",
        )

    text = replace_once(
        text,
        "    missing-pam) report_unsecured \"no lock screen is configured\" \"$(omarchy-i18n lock.unlockedNoLockScreen)\" ;;",
        "    missing-pam) omarchy-brightness-display off >/dev/null 2>&1 || true; sync_clamshell; exit 0 ;; # muyu-missing-pam-dpms-off",
        "omarchy-system-sleep-lock:missing-pam",
    )
    return text


def patch_idle_service_qml(text: str) -> str | None:
    changed = False
    if "dpmsWakePending" not in text:
        text = replace_once(
            text,
            "  property bool idledThisCycle: false\n  property bool screensaverStartedThisCycle: false",
            "  property bool idledThisCycle: false\n  property bool screensaverStartedThisCycle: false\n  property bool dpmsWakePending: false",
            "idle/Service.qml:prop",
        )
        text = replace_once(
            text,
            "    root.idledThisCycle = false\n    root.screensaverStartedThisCycle = false\n    runProcess(lockProcess, \"lock\", \"omarchy-system-lock\")",
            "    root.idledThisCycle = false\n    root.screensaverStartedThisCycle = false\n    root.dpmsWakePending = true\n    runProcess(lockProcess, \"lock\", \"omarchy-system-lock\")",
            "idle/Service.qml:lockSystem",
        )
        text = replace_once(
            text,
            "    if (root.idledThisCycle) runProcess(wakeProcess, \"wake\", \"omarchy-system-wake\")\n\n    root.idledThisCycle = false",
            "    if (root.idledThisCycle || root.dpmsWakePending) runProcess(wakeProcess, \"wake\", \"omarchy-system-wake\")\n    root.dpmsWakePending = false\n\n    root.idledThisCycle = false",
            "idle/Service.qml:cancelIdleCycle",
        )
        text = replace_once(
            text,
            "  function handleActiveSignal() {\n    if (!root.idledThisCycle) return",
            "  function handleActiveSignal() {\n    if (!root.idledThisCycle) {\n      if (root.dpmsWakePending) {\n        root.dpmsWakePending = false\n        runProcess(wakeProcess, \"wake\", \"omarchy-system-wake\")\n      }\n      return\n    }",
            "idle/Service.qml:handleActiveSignal",
        )
        changed = True

    if "function rearm(): string" not in text:
        text = replace_once(
            text,
            "    function toggle(): string {\n      return root.setIdleEnabled(root.stayAwake)\n    }\n  }",
            "    function toggle(): string {\n      return root.setIdleEnabled(root.stayAwake)\n    }\n\n"
            "    function rearm(): string {\n"
            "      if (idleMonitor.isIdle && !root.idledThisCycle) {\n"
            "        root.dpmsWakePending = false\n"
            "        idleMonitorRearmTimer.restart()\n"
            "        return \"rearmed\"\n"
            "      }\n"
            "      return \"noop\"\n"
            "    }\n  }",
            "idle/Service.qml:rearm",
        )
        changed = True

    return text if changed else None


TARGETS = [
    (Path("/usr/share/omarchy/shell/plugins/bar/Bar.qml"), patch_bar_qml),
    (Path("/usr/share/omarchy/shell/plugins/dock/DockWindow.qml"), patch_dockwindow_qml),
    (Path("/usr/share/omarchy/default/hypr/workspace-modes.lua"), patch_workspace_modes_lua),
    (Path("/usr/bin/omarchy-system-lock"), patch_system_lock),
    (Path("/usr/bin/omarchy-system-sleep-lock"), patch_system_sleep_lock),
    (Path("/usr/share/omarchy/shell/plugins/services/idle/Service.qml"), patch_idle_service_qml),
]


def atomic_write(target: Path, content: str, mode: int) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.muyu.", dir=str(target.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp_path, mode)
        os.chown(tmp_path, 0, 0)
        os.replace(tmp_path, target)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def main() -> int:
    check_only = "--check" in sys.argv[1:]
    bdir = BACKUP_ROOT / pkg_version_tag()
    changed = 0
    skipped = 0
    warnings = 0

    for path, fn in TARGETS:
        if not path.is_file():
            print(f"[muyu-omarchy] WARN missing target: {path}", file=sys.stderr)
            warnings += 1
            continue

        raw = path.read_bytes()
        text = raw.decode("utf-8")
        try:
            updated = fn(text)
        except Exception as exc:
            print(f"[muyu-omarchy] WARN {path}: {exc} (leaving upstream file untouched)", file=sys.stderr)
            warnings += 1
            continue

        if updated is None:
            print(f"[muyu-omarchy] OK   already applied: {path}")
            skipped += 1
            continue

        if check_only:
            print(f"[muyu-omarchy] NEED patch: {path}")
            changed += 1
            continue

        bdir.mkdir(parents=True, exist_ok=True)
        rel_backup = bdir / path.relative_to("/")
        if not rel_backup.exists():
            rel_backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, rel_backup)

        st = path.stat()
        atomic_write(path, updated, st.st_mode & 0o7777)
        new_sha = sha256_bytes(path.read_bytes())[:12]
        print(f"[muyu-omarchy] PATCHED {path} (sha256={new_sha}...)")
        changed += 1

    print(f"[muyu-omarchy] summary: changed={changed} already_ok={skipped} warnings={warnings}")
    if check_only:
        return 1 if (changed > 0 or warnings > 0) else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
