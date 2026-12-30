#!/usr/bin/env python3
"""Try each selected patch series on temporary copies of its input files."""
import argparse
import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = {
    "linux": ["arch/arm64/boot/dts/qcom/sm8635-xiaomi-muyu.dts"],
    "omarchy": [
        "shell/plugins/bar/Bar.qml",
        "shell/plugins/dock/AppGrid.qml",
        "shell/plugins/dock/DockWindow.qml",
        "default/hypr/workspace-modes.lua",
    ],
    "wvkbd": ["layout.mobintl.h"],
    "sheng_devauth": ["main.c"],
}


def check(name, source):
    with tempfile.TemporaryDirectory(prefix="muyu-") as tmp:
        tree = Path(tmp)
        for rel in FILES[name]:
            dest = tree / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / rel, dest)
        patches = sorted((ROOT / "patches" / name).glob("*.patch"))
        if not patches:
            raise SystemExit(f"No patches for {name}")
        for patch in patches:
            print(f"Applying {name}/{patch.name}", flush=True)
            subprocess.run(
                ["git", "apply", "--whitespace=error-all", str(patch)],
                cwd=tree, check=True,
            )
        for rel in FILES[name]:
            print(hashlib.sha256((tree / rel).read_bytes()).hexdigest(), rel)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in FILES:
        parser.add_argument(f"--{name}", type=Path, metavar="SOURCE")
    args = vars(parser.parse_args())
    if not any(args.values()):
        parser.error("select at least one source tree")
    for name, source in args.items():
        if source is not None:
            check(name, source)


if __name__ == "__main__":
    main()
