"""Read-only identification for RAM / 05 trials with #M6 through #M15 on muyu."""
# SPDX-License-Identifier: MIT
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys

RELEASE = "7.4.0-rc3-muyu-slim-00033-gb0bf31edffbe-dirty"
VERSIONS = {
    "#M15": ("2c65730115a288e7ae8948f206dbf82ee432f60b387502be3d03ec8b2f1e76d3",
             "fe683528423f15ca7dfdfe40bb42c55604f786df3dbeadc27c42d67a3599f12a"),
    "#M14": ("46016d3101b750a28a38bc7b3e58fd50ad30c2089095db80aadaa1336ace9ce6",
             "2f47d848d2e4a9b356d17087ab08c01f67cc11c5d3e349ee48d4f5e456a129c2"),
    "#M13": ("a4511fb86d4a4acb4083b5dc449756b511c72b8f8cb9cbd83525873848b5f39b",
             "74fc735f07d6310a60597d49a583fa11ef07327425a11cb57590974b5b42b215"),
    "#M12": ("a2e94c4cbc15d14ba2fc92d3a5e6f51de0dafb88bed92c3bfec69614310edbb4",
             "de789bb846510ef627ab404fca28634b04a2b4b0fa32e5efb388ec4861213c01"),
    "#M11": ("bdabdcfd35a3abc73b90af9bb0cc02ae5364ee883ddee19239fd586484778ccc",
             "e27ef799eac1f0f3f8bc871c1e64361f50a980509e1d1c3b153430fe3eccf030"),
    "#M10": ("161f9148def88c7203ee3453270a4041064c7510f4bba9e93b600eeeb8e93a53",
             "10350afe02bd17f9cff7588346ad49ed21fa894678f7b41a8acc06bf57a506ec"),
    "#M9": ("a4f44ba37acc9b0679b89293b1ed0c19a20e3cb649791ca9aea87ff429f49b90",
            "d46e18d92bb49578ab0c3449cb21f90e0c79c3a3229cf9a50d4141b91c5c9a2e"),
    "#M8": ("e87637e2e2b06998120f828102a3f619db4c145f87f9867c102e3393314c03a2",
            "7f2ccc82ec5414fe00d69d3569e716dde912f0a390d01702e719746efaebce5a"),
    "#M7": ("9fb5b6050e1657c707854ed9abdfa0208476f00ae0e888702d5f423ccc11a9ee",
            "63d0f2bd93792824ba0599853bcf589a2397766e47afe4686950d2985f3780e1"),
    "#11": ("625b45696d813fa1e79bbf3aedaec0ae8b930f0dc3b40969b3791d6c369c3833",
            "16b05ae573d479ea26590713cd3658c644fe1a1a91a57836cb4745c7c950c0c2"),
    "#M6": ("2bc5e25a92c3078bf25202aba311ed1959e623b94992a6a69868f0606d096d52",
            "b345e6e200bc49e84b731c4ec6f3c231fb0202b1cded960903cba715097048e0"),
}


def digest(b):
    return hashlib.sha256(b).hexdigest()


def identify(previous, current, release, version, banners, notes):
    """Return a build only for a new session with three matching observations."""
    if not all(re.fullmatch("[a-f0-9]{64}", value) for value in (previous, current)):
        return None
    if previous == current or release != RELEASE or len(banners) != 1:
        return None
    marker = version.partition(" ")[0]
    if marker not in VERSIONS or not banners[0].endswith(b" " + version.encode()):
        return None
    return marker if (digest(banners[0]), digest(notes)) == VERSIONS[marker] else None


def main(args):
    if len(args) != 1 or not re.fullmatch("[a-f0-9]{64}", args[0]):
        sys.exit("Expected the previous session's boot_id file SHA-256")
    try:
        current = digest(Path("/proc/sys/kernel/random/boot_id").read_bytes())
        info = os.uname()
        notes = Path("/sys/kernel/notes").read_bytes()
        banners = subprocess.check_output(
            ["/usr/bin/journalctl", "-k", "-b", "0", "-q", "-o", "cat", "--no-pager",
             "--grep=^Linux version "], timeout=10, stderr=subprocess.DEVNULL).splitlines()
    except (OSError, subprocess.SubprocessError):
        sys.exit("Inconclusive: kernel evidence unavailable")
    result = identify(args[0], current, info.release, info.version, banners, notes)
    if result is None:
        sys.exit("Inconclusive: session or kernel evidence mismatch")
    print(result)


if __name__ == "__main__":
    main(sys.argv[1:])
