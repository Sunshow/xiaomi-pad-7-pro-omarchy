# SPDX-License-Identifier: MIT
"""Exercise Android 15 shutdown command routing with an in-memory recorder only."""
from hashlib import sha256
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

def check(ok, why):
    if not ok:
        raise ValueError(why)

def load(name, pin):
    p=Path(name)
    check(p.is_file() and not p.is_symlink() and sha256(p.read_bytes()).hexdigest()==pin,name)
    return p.read_text()

def function(source,start):
    check(source.count(start)==1,start)
    a=source.index(start)
    end=source.index("\n}",a)+2
    return source[a:end]+"\n"

root=Path.cwd()
check(root.name=="power" and root.parent.name.startswith("bundle-m43.") and Path("/tmp") in root.parents
      and Path("/.dockerenv").is_file(),"isolated replay only")
init=load("reboot.cpp","3dc26c228f97f4a54d792ea93f63d8ac44673dd66bf62dbd1093e866f166fd84")
message=load("message.cpp","58f86149ef7eb028f11aa7cba29be60efe9f25687f7d42b37de82bb7b5daa66f")
utils=load("reboot_utils.cpp","472b0ddc36d04aa89dfafdaab923380c3a98ad510b344bb711867cd680403cfe")
check('static std::string init_fatal_reboot_target = "bootloader";' in utils and
      'void InstallRebootSignalHandlers()' in utils and
      'RebootSystem(ANDROID_RB_RESTART2, init_fatal_reboot_target);' in utils,"signal path")
snippet="".join([
    function(message,"bool update_bootloader_message_in_struct(bootloader_message* boot,"),
    function(message,"bool write_bootloader_message(const std::vector<std::string>& options,"),
    function(message,"bool write_reboot_bootloader(std::string* err)"),
    function(init,"static bool CommandIsPresent(bootloader_message* boot)"),
    function(init,"void HandlePowerctlMessage(const std::string& command)")])
check(not re.search(r'#include|/dev/|/sys/|/proc/|\b(?:syscall|open|reboot|ioctl|exec|system|write|read|fork|mount|unlink)\s*\(',snippet),"unexpected system access")
with TemporaryDirectory(dir=root) as folder:
    target=Path(folder)
    (target/"routing.inc").write_text(snippet)
    print("local excerpts",sha256(snippet.encode()).hexdigest(),flush=True)
    subprocess.run(["g++","-std=c++20","-Wall","-Wextra","-Werror","-g","-fsanitize=address,undefined",
                    "-I"+str(target),"replay.cc","-o",str(target/"test")],check=True,timeout=40)
    subprocess.run([str(target/"test")],check=True,timeout=12,stdin=subprocess.DEVNULL)
