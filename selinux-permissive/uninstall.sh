#!/system/bin/sh
# SELinux Permissive - uninstall.sh: restore the SELinux state visibility so
# a device without this module behaves stock. Policy (sepolicy.rule) removal
# is handled by Magisk automatically on module removal.

chmod 644 /sys/fs/selinux/enforce 2>/dev/null
if command -v resetprop >/dev/null 2>&1; then
    resetprop --delete ro.build.selinux 2>/dev/null
    # ro.boot.* can be overridden on the fly by resetprop; boot-time value
    # reappears naturally after the next reboot.
fi