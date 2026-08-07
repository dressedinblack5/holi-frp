---
description: Motorola FRP bypass workflow on bangkk/XT2347-1 — flash clean LineageOS, Magisk root, wipe frp partition, optional MindTheGapps. Delegates to holi-agent. $ARGUMENTS=stage (flash|root|wipe|gapps|full) optional.
agent: holi-agent
---

You are executing the verified Motorola FRP-bypass workflow for a `bangkk`/XT2347-1 device.
Read the authoritative runbook FIRST: `moto-unlock-FRP-RUNBOOK.md`. Then load the
`moto-frp` skill for the exact verified commands and dead-ends to avoid.

Project artifacts:
- ROM: `lineage/lineage-23.2-20260731-nightly-bangkk-signed.zip`
- GApps: `lineage/MindTheGapps-16.0.0-arm64-20260409_073023.zip`
- Magisk: `lineage/Magisk-v30.7.apk`; `lineage/boot.img`
- Runbook: `moto-unlock-FRP-RUNBOOK.md`

$ARGUMENTS shares the target stage (default "full"):
- `full`  : A then B then C then D (default)
- `flash` : clean LineageOS via recovery `adb sideload`
- `root`  : Magisk patch + `fastboot flash boot`
- `wipe`  : wipe `frp` partition via `dd` over root
- `gapps` : vendor the MindTheGapps-16.0.0-arm64 via recovery sideload

CRITICAL RULES:
1. Never run `fastboot update` or `fastboot erase frp` — both are dead-ends
   (documented in the runbook).
2. Verify the device serial matches ZY32HTHCBZ before destructive commands.
3. Flash/wipe are irreversible — confirm each destructive step with the user first.
4. If `adb root` reports "ADB Root access is disabled", instruct the user to enable
   Settings → Developer options → Root access → ADB, then retry.
5. After each phase, verify state (adb shell getprop / su -c id / byte check) before
   proceeding.