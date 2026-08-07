"""Wizard flow tests using a FakeProbe + scripted prompts (no hardware)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from holifrp.device import REGISTERED_SERIAL, DeviceSnapshot, DeviceState
from holifrp.wizard import Wizard

VALID_KEY = "ABCDEFGHIJ0123456789"

# Valid unlock data fragments (from test_portal.py FRAGMENTS)
UNLOCK_FRAGMENTS = [
    "(bootloader) 0000000000000000",
    "(bootloader) 1111",
    "(bootloader) 2222222222222222222222222222222222222222",
    "(bootloader) 33333333333333333333333333333333",
    "(bootloader) 4444",
]
UNLOCK_DATA_ASSEMBLED = (
    "0000000000000000#1111#2222222222222222222222222222222222222222"
    "#33333333333333333333333333333333"
    "#4444"
)


class FakeProbe:
    def __init__(self, snap, unlocked=True, rollback=None, snapshot_status=None) -> None:
        self._snap = snap
        self._unlocked = unlocked
        self._rollback = rollback
        self._snapshot_status = snapshot_status

    def probe(self) -> DeviceSnapshot:
        return self._snap

    def unlocked(self) -> bool | None:
        return self._unlocked

    def rollback_index(self) -> int | None:
        return self._rollback

    def snapshot_update_status(self) -> str | None:
        return self._snapshot_status

    def _getvar(self, key: str) -> str | None:
        if key == "cid":
            return "TEST_CID_12345"
        return None


class FakeRegistry:
    def __init__(self, spec) -> None:
        self._spec = spec

    def by_serial_or_product(self, product: str | None):
        return self._spec


def make_spec(**overrides):
    base = dict(
        tier=1,
        tier_label="Tier A",
        marketing="Moto G84 5G",
        codename="bangkk",
        models=["XT2347-1"],
        region_fw_url_prefix="https://example.test/fw",
        erase_list_on_reflash=["carrier", "userdata"],
        raw={"rollback_index": 3},
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def run_wizard(probe, registry, answers: list[str]):
    prompts: list[str] = []
    printed: list[str] = []

    def prompt(question: str) -> str:
        prompts.append(question)
        return answers.pop(0) if answers else ""

    def print_fn(text: str) -> None:
        printed.append(text)

    Wizard(probe, registry, prompt=prompt, print_fn=print_fn).run()
    return prompts, printed


def fastboot_snap(product: str = "bangkk") -> DeviceSnapshot:
    return DeviceSnapshot(DeviceState.FASTBOOT, None, "fastboot", REGISTERED_SERIAL, product)


def test_run_absent_no_owner_gate() -> None:
    probe = FakeProbe(DeviceSnapshot(DeviceState.ABSENT, None, None, None, None))
    _, printed = run_wizard(probe, FakeRegistry(make_spec()), [])
    assert any("No Motorola device detected" in line for line in printed)


def test_run_ambiguous_no_owner_gate() -> None:
    snap = DeviceSnapshot(DeviceState.AMBIGUOUS, None, None, None, None, serials=["A", "B"])
    probe = FakeProbe(snap)
    prompts, printed = run_wizard(probe, FakeRegistry(make_spec()), [])
    assert prompts == []
    assert any("Multiple devices attached" in line for line in printed)
    assert any("-s <serial>" in line for line in printed)


def test_owner_gate_declines_stops_flow() -> None:
    probe = FakeProbe(fastboot_snap(), snapshot_status="none")
    prompts, printed = run_wizard(probe, FakeRegistry(make_spec()), ["n"])
    assert prompts == ["Is the device owner present and confirming authorization? [y/N] "]
    assert not any("Step: unlock data" in line for line in printed)


def test_full_tier1_happy_path(registry) -> None:
    probe = FakeProbe(fastboot_snap(), unlocked=False, snapshot_status="none")
    prompts, printed = run_wizard(
        probe,
        registry,
        ["y", *UNLOCK_FRAGMENTS, "", VALID_KEY, "", "y", "", "", "stock"],
    )
    text = "\n".join(printed)
    assert "Model :" in text
    assert "Step: unlock data" in text
    assert "Unlock URL" in text
    assert "Eligibility URL" in text
    assert "CID (processor UID)" in text
    assert "Step: unlock key" in text
    assert "Key captured" not in text  # Key should not be printed
    assert "Step: reflash" in text
    assert "erase partitions: carrier, userdata" in text
    assert "IMEI SAFETY" in text
    assert "fastboot erase persist" in text


def test_already_unlocked_skips_portal(registry) -> None:
    probe = FakeProbe(fastboot_snap(), unlocked=True, snapshot_status="none")
    prompts, printed = run_wizard(
        probe,
        registry,
        ["y", "y", "", "", "lineage"],
    )
    text = "\n".join(printed)
    assert "Bootloader already unlocked" in text
    assert "skipping get_unlock_data / UNIQUE_KEY" in text
    assert "Step: confirm unlock" in text
    assert "Step: reflash" in text
    # No portal fragments / key prompts when already unlocked.
    assert not any("Fragment:" in p for p in prompts)
    assert not any("UNIQUE_KEY" in p for p in prompts)


def test_downgrade_gate_blocks_older_target() -> None:
    spec = make_spec(raw={"rollback_index": 3})
    probe = FakeProbe(fastboot_snap(), rollback=5)
    w = Wizard(probe, FakeRegistry(spec), print_fn=lambda _t: None)
    with pytest.raises(SystemExit) as exc:
        w._downgrade_gate(spec)
    assert exc.value.code == 1


def test_downgrade_gate_passes_newer_target() -> None:
    spec = make_spec(raw={"rollback_index": 5})
    probe = FakeProbe(fastboot_snap(), rollback=3)
    printed: list[str] = []
    w = Wizard(probe, FakeRegistry(spec), print_fn=printed.append)
    w._downgrade_gate(spec)
    assert not any("Downgrade blocked" in line for line in printed)


def test_downgrade_gate_warns_when_uncomparable() -> None:
    spec = make_spec(raw={})
    probe = FakeProbe(fastboot_snap(), rollback=None)
    printed: list[str] = []
    w = Wizard(probe, FakeRegistry(spec), print_fn=printed.append)
    w._downgrade_gate(spec)
    assert any("Cannot compare rollback index" in line for line in printed)


def test_checksums_aborts_on_failure(tmp_path: Path) -> None:
    d = tmp_path / "fw"
    d.mkdir()
    (d / "gpt.bin").write_bytes(b"G")
    # Manifest claims a hash for a file that does not exist on disk.
    (d / "checksums.txt").write_text("0" * 64 + "  gpt.bin\n" + "1" * 64 + "  vbmeta.img\n")
    spec = make_spec()
    w = Wizard(FakeProbe(fastboot_snap()), FakeRegistry(spec), print_fn=lambda _t: None)
    prompts: list[str] = []
    answers = iter([str(d)])
    w.prompt = lambda q: (prompts.append(q), next(answers))[1]
    with pytest.raises(SystemExit) as exc:
        w._checksums(spec)
    assert exc.value.code == 1


def test_backup_guides_nv_partitions() -> None:
    printed: list[str] = []
    w = Wizard(FakeProbe(fastboot_snap()), FakeRegistry(make_spec()), print_fn=printed.append)
    prompts: list[str] = []
    answers = iter([""])
    w.prompt = lambda q: (prompts.append(q), next(answers))[1]
    w._backup()
    text = "\n".join(printed)
    assert "persist" in text and "modemst1" in text and "fsg" in text
    assert "QPST/QFIL QCN" in text


def test_reach_fastboot_os_autoreboots() -> None:
    """In the OS with a serial, intake auto-reboots to fastboot to read product."""
    os_snap = DeviceSnapshot(DeviceState.OS, "device", None, "SERIAL1", None)
    fb_snap = fastboot_snap("bangkk")

    class RebootProbe:
        def __init__(self) -> None:
            self.reboot_calls: list[str] = []
            self._n = 0

        def reboot_to_bootloader(self, serial: str | None = None) -> None:
            self.reboot_calls.append(serial or "")

        def probe(self) -> DeviceSnapshot:
            self._n += 1
            return fb_snap if self._n > 1 else os_snap

    probe = RebootProbe()
    printed: list[str] = []
    w = Wizard(probe, FakeRegistry(make_spec()), print_fn=printed.append)
    w.prompt = lambda _q: ""

    w._reach_fastboot(os_snap)
    assert probe.reboot_calls == ["SERIAL1"]
    assert any("Auto-rebooting" in line for line in printed)


def test_serial_gate_withholds_destructive_guidance() -> None:
    bad_snap = DeviceSnapshot(DeviceState.FASTBOOT, None, "fastboot", "SERIAL1", "bangkk")
    printed: list[str] = []
    w = Wizard(FakeProbe(bad_snap), FakeRegistry(make_spec()), print_fn=printed.append)
    assert not w._serial_ok(bad_snap)
    text = "\n".join(printed)
    assert "Not the registered device" in text
    assert "destructive guidance withheld" in text


def test_unregistered_serial_aborts_without_confirmation() -> None:
    """UNREGISTERED probe state blocks the run unless the technician confirms."""
    snap = DeviceSnapshot(DeviceState.UNREGISTERED, None, "fastboot", "SERIAL1", "bangkk")
    probe = FakeProbe(snap)
    prompts, printed = run_wizard(probe, FakeRegistry(make_spec()), ["n"])
    text = "\n".join(printed)
    assert "Unregistered device serial" in text
    assert "not in this device profile's allowlist" in text
    assert "Aborted - unregistered device not confirmed" in text
    assert not any("Step: reflash" in line for line in printed)
    assert not any("Step: unlock data" in line for line in printed)
    assert prompts.count("Proceed with this unregistered device anyway? [y/N] ") == 1


def test_unregistered_serial_confirmed_proceeds() -> None:
    """On explicit 'yes', an unregistered device proceeds, flagged in _confirm_target."""
    unreg_snap = DeviceSnapshot(DeviceState.UNREGISTERED, None, "fastboot", "OTHERDEV", "bangkk")
    probe = FakeProbe(unreg_snap, unlocked=True, snapshot_status="none")
    prompts, printed = run_wizard(probe, FakeRegistry(make_spec()), ["y", "y", "y", "y", "y"])
    text = "\n".join(printed)
    assert "Proceed with this unregistered device anyway? [y/N] " in prompts
    assert "This serial is unregistered but was explicitly confirmed" in text
    assert "Step: reflash" in text
