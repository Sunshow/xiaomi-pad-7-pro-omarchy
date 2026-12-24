# SPDX-License-Identifier: MIT
"""Link the pinned read functions into a diskless guest, with simulated properties and GPT."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys

from prepare import PINS, check

case, name = sys.argv[1:]
if case not in ("a", "b") or not name.isalnum():
    raise ValueError("case or output")
check(PINS)
check({"init.c": "a979dae12b40beeafa8f27d6790f03cf42ee818e98afaeddfebd505aa58056b5",
       "prepare.py": "ab258a75c96140aa69042248c1e489a926669ea94df1fbe2ad0e47b9b013439e",
       "exercise.py": "013a5c74bda3485bd4cf9d22d0fc94b2847475ce6a509728d6f227c382c05123",
       "check_slot_consumers.py": "3b9346d250e0e54ff11bfc0df81ee5d95142345dab706e4cc98f171e5c45b691",
       "boot_config.cpp": "5576a474d7f7061902445d91c263aa599a29af6841e526315d857b7e22d31ef3"})
from check_slot_consumers import build, excerpt


def once(text, before, after):
    if text.count(before) != 1:
        raise ValueError(before)
    return text.replace(before, after)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


out = Path(name)/"dual"
out.mkdir(parents=True)
for f in PINS:
    if not Path(f).is_absolute():
        shutil.copyfile(f, out/f)
reader = Path("boot_config.cpp").read_text()
license_text = excerpt(reader, "/*", "*/") + "*/\n"
functions = excerpt(reader, "void ImportBootconfigFromString(", "void ImportBootconfig(")
test = once(Path("consumer.cc").read_text(), "// AOSP_BOOTCONFIG_READER", license_text + functions)
init = Path("init.c").read_text()
init = once(init, "int main(void)", test + "\nint main(void)")
init = once(init, 'dprintf(1, "MUYU-LAB cfgA=', 'test_consumers();\n\t\tdprintf(1, "MUYU-LAB cfgA=')
# Source excerpts with their notices stay in the isolated build directory.
(out/"slot.cc").write_text(build().split("void verify(")[0]+init)
subprocess.run(["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-Os", "-static", "-s",
                "slot.cc", "-o", "lab-init"], cwd=out, check=True)
builder = once(Path("prepare.py").read_text(), PINS["lab-init"], digest(out/"lab-init"))
builder = once(builder, 'androidboot.slot_suffix = "_a"', 'androidboot.slot_suffix = "_'+case+'"')
(out/"prepare.py").write_text(builder)
subprocess.run([sys.executable, "-Bu", "prepare.py"], cwd=out, check=True)
program = once(Path("exercise.py").read_text(),
               "24748ee6b2981a0ab4bc500d72b96eb36f56278ebfb4f4bbfc3eee1307a3a779",
               digest(out/"synthetic.efi"))
program = once(program, '"MUYU-LAB cfgA=1 cfgB=0', '"MUYU-REF rows=19 logical=8 current='+case.upper()+
               ' active=B success=1 conflict=detected", "MUYU-LAB cfgA='+str(int(case == "a"))+
               ' cfgB='+str(int(case == "b")))
(out/"run.py").write_text(program)
subprocess.run([sys.executable, "-Bu", "run.py", "android", "readers"], cwd=out, check=True, timeout=65)
