#!/system/bin/sh
# SELinux Permissive - post-fs-data stage (runs just after /data is mounted,
# before Zygote). The visible half of the combo: flips the kernel-global
# enforcing flag to permissive, then hides the state from non-root apps.
# Re-applied every boot (nothing survives a reboot - the module IS the
# persistence mechanism).

MODDIR=${0%/*}

# 1. Flip global SELinux mode to permissive.
if command -v setenforce >/dev/null 2>&1; then
    setenforce 0 2>/dev/null \
        || printf '0' > /sys/fs/selinux/enforce
else
    printf '0' > /sys/fs/selinux/enforce
fi

# 2. Hide permissive state from non-root apps: the enforce node is
#    world-readable (0644) by default; apps read ro.boot.selinux.
chmod 640 /sys/fs/selinux/enforce
if command -v resetprop >/dev/null 2>&1; then
    resetprop -n ro.boot.selinux enforcing
    resetprop --delete ro.build.selinux 2>/dev/null
fi