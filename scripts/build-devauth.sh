#!/bin/bash
set -euo pipefail

# Build xiaomi_devauth on the tablet (Arch Linux ARM, native aarch64).
# Source: https://github.com/map220v/sheng_devauth
# Authenticates the official Xiaomi Pad 7 Pro magnetic keyboard over QTEE
# (/dev/tee0 + devauth.mbn + /dev/nanosic_auth) so it does not disconnect after
# ~8-10 minutes.
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMMIT="8235e2ab34894178e03e86165318b364aa57b064"
SRC="$ROOT/work/sheng_devauth"
PATCH="$ROOT/patches/sheng_devauth/01-muyu-devauth.patch"
[[ -f "$PATCH" ]] || { echo "missing patch: $PATCH" >&2; exit 1; }
mkdir -p "$ROOT/work"
mkdir "$SRC" || { echo "use a fresh work/sheng_devauth directory" >&2; exit 1; }
git -C "$SRC" init -q
git -C "$SRC" fetch --depth 1 https://github.com/map220v/sheng_devauth.git "$COMMIT"
git -C "$SRC" checkout --detach "$COMMIT"
git -C "$SRC" apply --check "$PATCH"
git -C "$SRC" apply "$PATCH"

cd "$SRC"
make CFLAGS="-O2 -Wall -Wextra" xiaomi_devauth
sha256sum xiaomi_devauth
printf 'Built %s/xiaomi_devauth\n' "$SRC"
