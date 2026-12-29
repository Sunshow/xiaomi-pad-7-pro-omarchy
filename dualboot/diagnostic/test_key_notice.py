# SPDX-License-Identifier: MIT
"""Use synthetic append-only files. Never show a notification or read device data."""
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
import io
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent.resolve()))
import key_notice as notice


class Alerts(unittest.TestCase):
    def test_new_listener(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root)/"live"/"key.txt"
            p.parent.mkdir()
            pieces = iter([b"checking\n", notice.WAIT[:5], notice.WAIT[5:]+b"\n"])
            def append(_):
                with p.open("ab") as f:
                    f.write(next(pieces))
            calls = []
            with patch.object(notice.time, "sleep", append), redirect_stdout(io.StringIO()):
                self.assertTrue(notice.watch(p, lambda: calls.append(1), 1))
            self.assertEqual(calls, [1])
            with self.assertRaises(FileExistsError):
                notice.watch(p, self.fail, 1)

    def test_no_late_or_false_prompt(self):
        line = notice.WAIT+b"\n"
        for data in (b"", notice.WAIT, b"prefix "+line, line*2, line+b"failure\n",
                     *(line+t+b"\n" for t in notice.STOP), *(t+b"\n"+line for t in notice.STOP)):
            with self.subTest(data=data):
                self.assertFalse(notice.ready(data))

    def test_foreground(self):
        wait = notice.WAIT+b"\n"
        stop = notice.STOP[0]+b"\n"
        for data, want in [(b"precheck\n"+wait+stop, 1), (wait+wait, 1),
                           (b"prefix "+wait, 0), (notice.WAIT, 0), (stop+wait, 0),
                           (wait.replace(b"\n", b"\r\n"), 1), (b"", 0)]:
            with self.subTest(data=data), tempfile.TemporaryDirectory() as root:
                p = Path(root)/"live"/"key.txt"
                p.parent.mkdir()
                out, err = io.BytesIO(), io.StringIO()
                calls = []
                with redirect_stderr(err):
                    notice.record(p, io.BytesIO(data), out, lambda: calls.append(out.getvalue()))
                self.assertEqual(len(calls), want)
                self.assertEqual(p.read_bytes(), data)
                self.assertEqual(out.getvalue(), data)
                self.assertEqual(err.getvalue().count("FASTBOOT"), want)
                if calls:
                    self.assertNotIn(stop, calls[0])
                with self.assertRaises(FileExistsError):
                    notice.record(p, io.BytesIO(wait), out, self.fail)

    def test_notification_failure_keeps_key_log(self):
        data = notice.WAIT+b"\n"+notice.STOP[-1]+b"\n"
        with tempfile.TemporaryDirectory() as root, redirect_stderr(io.StringIO()) as err:
            p = Path(root)/"live"/"key.txt"
            p.parent.mkdir()
            def denied():
                raise OSError("denied")
            notice.record(p, io.BytesIO(data), io.BytesIO(), denied)
            self.assertIn("Mac 通知未发出", err.getvalue())
            self.assertEqual(data, p.read_bytes())

    def test_short_timeout(self):
        with tempfile.TemporaryDirectory() as root, redirect_stdout(io.StringIO()):
            p = Path(root)/"live"/"key.txt"
            p.parent.mkdir()
            self.assertFalse(notice.watch(p, self.fail, 0))
            with self.assertRaises(ValueError):
                notice.watch(p.parent/"other", self.fail, 0)


if __name__ == "__main__":
    unittest.main()
