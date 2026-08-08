# selinux-permissive — Magisk module

Forces **SELinux permissive** on `bangkk` (Moto G84 5G / XT2347-1) running
LineageOS 23.2 (Android 16, kernel 5.4.302-moto, Magisk v30.x). Built for the
repair-shop FRP workflow in this repo (`README.md`, `moto-unlock-FRP-RUNBOOK.md`).

## How it works (two complementary halves)

1. **`sepolicy.rule` → `permissive *`** — magiskinit injects this into the
   policy at early boot, marking *every* domain permissive. Stealth: the
   kernel-global flag is untouched, so `getenforce` still reports `Enforcing`
   while nothing is actually enforced.
2. **`post-fs-data.sh` → `setenforce 0`** — flips the global flag so
   `getenforce` visibly reports `Permissive`, then hides the state from apps
   (`chmod 640` on the enforce node, `resetprop -n ro.boot.selinux enforcing`).
   `service.sh` re-applies after `sys.boot_completed` as insurance against
   vendor re-assertion.

Nothing survives a reboot — the module re-applies at every boot. That is the
persistence mechanism.

> Note: Magisk's own rules already make the `magisk` (su) domain permissive,
> so `su -c dd` on block partitions works even without this module. This
> module exists to make the *whole* device permissive (adb `shell` domain,
> apps, tools).

## Build

```bash
make module-zip        # produces selinux-permissive.zip
# or manually:
cd selinux-permissive && zip -r ../selinux-permissive.zip . -x README.md
```

`module.prop` must sit at the zip root (it does — we zip the directory
contents, not the directory itself). `META-INF` is **not** needed: the Magisk
app injects its own installer when you "Install from storage".

## Install

1. `adb push selinux-permissive.zip /sdcard/Download/`
2. Magisk app → Modules → **Install from storage** → pick the zip.
3. Reboot.

## Verify (per boot)

```bash
adb shell su -c getenforce           # expect: Permissive
adb shell cat /sys/fs/selinux/enforce  # expect: 0
adb shell getprop ro.boot.selinux      # expect: enforcing (masked)
adb shell su -c 'dmesg | grep -i avc'  # denials logged, not enforced
```

If it reads `Enforcing` after reboot, the module script didn't run (module
disabled in Magisk, or the kernel is always-enforce).

## Uninstall

Magisk app → Modules → remove, or flash the zip again. `uninstall.sh`
restores `chmod 644` on the enforce node and clears the `resetprop` override;
the `sepolicy.rule` injection is removed by Magisk itself.

## Warnings

- **Security:** this disables SELinux enforcement system-wide — do not keep
  it on a daily-driver device.
- **Play Integrity will fail** (hardware-backed TEE attestation) — expected
  and irrelevant for the repair-shop flow.
- **Always-enforcing kernels** (stock Samsung etc.) ignore `setenforce` —
  bangkk's moto 5.4 kernel enables `CONFIG_SECURITY_SELINUX_DEVELOP`, so it
  works here.

## Layout

```
selinux-permissive/
  module.prop        manifest (id/name/version/author/description)
  sepolicy.rule      permissive * → injected at policy load
  post-fs-data.sh    setenforce 0 + hide state
  service.sh         re-apply after boot_completed
  customize.sh       install-time warning banner
  uninstall.sh       restore stock visibility
```
