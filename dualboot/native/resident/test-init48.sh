# SPDX-License-Identifier: MIT
# Run the archived BusyBox in a scratch dir, with only path prefixes translated.
set -eu
test -f /.dockerenv
case "$PWD" in /test/menu48.*) ;; *) exit 2 ;; esac
for mode in plain confirmed wrongmount badarg; do
    out=$(mktemp -d ./init-test-XXXXXXXX)
    mkdir -p "$out"/{bin,dev,proc,run}
    cp files/{muyu-a,muyu-native.service} "$out/"
    cp files/bin/busybox "$out/bin/"
    for x in grep cp mkdir chmod ln; do
        test "$(readlink files/bin/$x)" = /bin/busybox
        ln -s busybox "$out/bin/$x"
    done
    echo 'set -u' > "$out/init"
    sed -n '/^if .*--native-a .*then$/,/^fi$/p' files/init |sed -e 's| /run/| ./run/|g;s| /proc/| ./proc/|g;s| /prepare-a | ./prepare-a |g;s| /muyu-native.service | ./muyu-native.service |g;s|>/dev/|>./dev/|g;s|tmpfs ./run tmpfs|tmpfs /run tmpfs|g' >> "$out/init"
    grep -q -- '--native-a' "$out/init"
    grep -qx 'exec /init --native-a' "$out/muyu-a"
    echo 'tmpfs /run tmpfs rw,relatime 0 0' > "$out/proc/mounts"
    (
        cd "$out"
        export PATH="$PWD/bin"
        case "$mode" in
            plain) busybox sh init ;;
            confirmed) busybox sh init --native-a ;;
            wrongmount) echo 'rootfs /run ramfs rw 0 0' >proc/mounts; busybox sh init --native-a ;;
            badarg) busybox sh init --native-b ;;
        esac
    )
    s="$out/run/systemd/system"
    if test "$mode" = confirmed; then
        cmp "$s/muyu-native.service" files/muyu-native.service
        cmp "$s/multi-user.target.wants/muyu-native.service" files/muyu-native.service
        grep -qx M48-confirmed-A "$out/run/muyu-native/confirmed-a"
        test "$(stat -c '%a:%u:%g' "$out/run/muyu-native/confirmed-a")" = 600:0:0
        test "$(stat -c '%a:%u:%g' "$s/muyu-native.service")" = 644:0:0
        test "$(stat -c '%a:%u:%g' "$out/run/muyu-native")" = 700:0:0
        grep -q "staged native A" "$out/dev/kmsg"
    else
        test ! -e "$s/muyu-native.service"
        test ! -e "$out/run/muyu-native"
    fi
    echo "PASS initramfs $mode"
done
