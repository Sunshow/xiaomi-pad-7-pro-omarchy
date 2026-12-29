# SPDX-License-Identifier: MIT
"""Mac-only notification for a new, short-lived volume-down listener log.

No device or key access. Use --tee for a fresh live key phase. This
observer never executes the trial, controls it, or grants reboot permission.
"""
import os
from pathlib import Path
import stat
import subprocess
import sys
import time

WAIT = b"waiting for volume down only"
STOP = (b"physical volume down confirmed", b"requesting normal reboot", b"no hold; no reboot")
SCRIPT = ('display notification "现在按住平板音量下，看到 FASTBOOT 立刻松开。菜单出现后等 15 秒。" '
          'with title "小米平板 · 按键提醒" sound name "Glass"')


def ready(data):
    rows = data.splitlines()
    return (data.endswith(b"\n") and rows[-1] == WAIT and rows.count(WAIT) == 1
            and not any(s in data for s in STOP))


def notify():
    subprocess.run(["/usr/bin/osascript", "-e", SCRIPT], check=True, timeout=4)


def watch(path, alert=notify, timeout=90):
    if path.name != "key.txt" or path.parent.name != "live" or not path.parent.is_dir():
        raise ValueError("expected the live/key.txt path for a new test")
    if os.path.lexists(path):
        raise FileExistsError("old listener log")
    print("notification observer ready", flush=True)
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        if os.path.lexists(path):
            flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
            with os.fdopen(os.open(path, flags), "rb") as stream:
                st = os.fstat(stream.fileno())
                if not stat.S_ISREG(st.st_mode) or st.st_size > 65536:
                    raise ValueError("unexpected log")
                data = stream.read(65537)
                if any(s in data for s in STOP):
                    return False
                if ready(data):
                    # A read can update atime even when the contents have not changed.
                    current = path.lstat()
                    if (abs(time.time() - st.st_mtime) > 3 or not os.path.samestat(current, st)
                            or current.st_size != st.st_size or current.st_mtime_ns != st.st_mtime_ns):
                        return False
                    alert()
                    return True
        time.sleep(.1)
    return False


def record(path, source, output, alert=notify):
    """Mirror the live key phase only. Preserve logs if macOS rejects the alert."""
    if path.name != "key.txt" or path.parent.name != "live" or path.parent.is_symlink():
        raise ValueError("expected a fresh live/key.txt")
    # Exclusive creation prevents reusing a previous listening session.
    sent = stopped = False
    with path.open("xb", buffering=0) as log:
        for line in source:
            log.write(line)
            output.write(line)
            output.flush()
            stopped |= any(marker in line for marker in STOP)
            if not sent and not stopped and line.rstrip(b"\r\n") == WAIT and line.endswith(b"\n"):
                sent = True
                print("🔔 现在按住平板音量下，看到 FASTBOOT 立即松开。", file=sys.stderr, flush=True)
                try:
                    alert()
                except (OSError, subprocess.SubprocessError) as exc:
                    print(f"Mac 通知未发出，请使用会话提醒。{exc}", file=sys.stderr, flush=True)
    return sent


if __name__ == "__main__":
    if sys.platform != "darwin":
        sys.exit("macOS only")
    if len(sys.argv) == 3 and sys.argv[1] == "--tee":
        os.umask(0o077)
        record(Path(sys.argv[2]), sys.stdin.buffer, sys.stdout.buffer)
    elif len(sys.argv) == 2:
        print("notification requested" if watch(Path(sys.argv[1])) else "no notification")
    else:
        sys.exit("usage: key_notice.py [--tee] NEW_DIRECTORY/live/key.txt")
