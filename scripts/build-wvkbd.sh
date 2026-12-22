#!/bin/bash
set -euo pipefail

# Build wvkbd on the tablet (Arch Linux ARM, native aarch64).
# Source: https://github.com/jjsullivan5196/wvkbd
# Only build in a new directory. Install the keyboard separately after review.
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMMIT="a7a1d7fd0af0a0bb0bb5e193eb849078ad9095a6"
SRC="$ROOT/work/wvkbd"
PATCH="$ROOT/patches/wvkbd/01-mobintl-muyu.patch"
[[ -f "$PATCH" ]] || { echo "missing patch: $PATCH" >&2; exit 1; }
mkdir -p "$ROOT/work"
mkdir "$SRC" || { echo "use a fresh work/wvkbd directory" >&2; exit 1; }
git -C "$SRC" init -q
git -C "$SRC" fetch --depth 1 https://github.com/jjsullivan5196/wvkbd.git "$COMMIT"
git -C "$SRC" checkout --detach "$COMMIT"
git -C "$SRC" apply --check "$PATCH"
git -C "$SRC" apply "$PATCH"

cd "$SRC"
for dep in wayland-client xkbcommon pangocairo; do
  pkg-config --exists "$dep" || {
    echo "missing pkg-config dependency: $dep" >&2
    exit 1
  }
done
command -v wayland-scanner >/dev/null || {
  echo "missing wayland-scanner" >&2
  exit 1
}

make LAYOUT=mobintl -j"$(nproc)" wvkbd-mobintl
sha256sum wvkbd-mobintl
printf 'Built %s/wvkbd-mobintl\n' "$SRC"
