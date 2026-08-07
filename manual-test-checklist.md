# holi-frp — Manual Test Checklist

> For the repair-shop technician who runs the app against real hardware.
> Automated suite covers 51 unit tests offline (`make test`); this covers the
> hardware-backed paths only a human + a real phone can validate.

## 0. Preflight (no phone)

- [ ] `make test` — lint + format + 51 tests green
- [ ] `make smoke` — imports, GUI builds headless, `holi-frp start --help` works
- [ ] `holi-frp start` with **no device** connected → prints "No Motorola device detected", exits cleanly, no crash

## 1. CLI wizard — multi-device safety

Setup: two devices attached (or one adb + one fastboot device).

- [ ] `holi-frp start` → detects multiple serials, lists them, refuses to continue
- [ ] `holi-frp start -s <SERIAL1>` → proceeds with only that device
- [ ] `holi-frp start -s <bogus>` → no matching device, handled gracefully

## 2. CLI wizard — owner + key gates

- [ ] Owner gate: answer `n` → flow stops before any unlock data is shown
- [ ] Owner gate: answer `y` → unlock data (portal URL, CID, model) printed
- [ ] Paste a 20-char alnum key → accepted
- [ ] Paste a malformed key → rejected with a clear message
- [ ] Confirm `flashing_unlocked` gate: locked device blocks reflash until unlocked

## 3. CLI wizard — reflash safety (the critical section)

- [ ] Downgrade gate: target firmware rollback index < device's → **aborts** with
      "Downgrade blocked"
- [ ] Downgrade gate: comparable and safe → proceeds
- [ ] Downgrade gate: indices unreadable → yellow "cannot compare, must manually
      confirm" warning shown
- [ ] Backup step: persist / modemst1 / modemst2 / fsg / fsc dd backup + QPST/QFIL
      QCN path both mentioned
- [ ] Checksum step: firmware dir with a good `checksums.txt` → verified OK
- [ ] Checksum step: tampered file or missing image → **aborts** before flashing
- [ ] Checksum step: no manifest → offers to generate one from *.img/*.bin
- [ ] Anti-erase warning: explicitly printed — `erase persist` / `erase modemst1/2`
      / `erase oem` / `erase nvdata` all listed as never-run
- [ ] The wizard **only prints** commands — nothing is executed for you

## 4. GUI (`holi-frp-gui`)

- [ ] Window opens, title "holi-frp — FRP Recovery Console"
- [ ] Serial dropdown populates / Refresh finds the device
- [ ] **Start** runs a job; wizard output streams live into the embedded console
- [ ] **Abort** mid-prompt → job stops, Start re-enables, no hang
- [ ] Bottom input row runs `adb`/`fastboot` commands with `-s <serial>` injected
- [ ] Dangerous command (`fastboot erase persist`) → warning dialog, default **No**
- [ ] Two jobs back-to-back: Start → finish → Start again works cleanly

## 5. Post-flash sanity

- [ ] Device reboots, boots to the flashed OS
- [ ] IMEI intact (`*#06#` or Settings → About) — modemst/persist untouched
- [ ] Wi-Fi/network works (persist not corrupted)
- [ ] FRP cleared where applicable (device boots past Google sign-in)

## Failure log

| Step | Result | Notes |
|------|--------|-------|
|      |        |       |
