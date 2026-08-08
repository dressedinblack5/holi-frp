#!/system/bin/sh
# SELinux permissive - service.sh (late_start). Belt-and-suspenders: re-applies
# permissive after boot completes to catch vendor/ROM scripts that re-assert
# enforcing later in the boot chain. On clean LineageOS this is a no-op.

MODDIR=${0%/*}

(
    until [ "$(getprop sys.boot_completed)" = "1" ]; do
        sleep 5
    done
    if command -v setenforce >/dev/null 2>&1; then
        setenforce 0 2>/dev/null \
            || printf '0' > /sys/fs/selinux/enforce
    else
        printf '0' > /sys/fs/selinux/enforce
    fi
) &