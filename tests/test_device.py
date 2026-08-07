"""Device probe tests driven by fake adb/fastboot shim executables.

Each test plants an executable shim on PATH, so ``DeviceProbe`` runs it like a
real binary (no mocks, no pytest-mock dependency).
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from holifrp.device import DeviceProbe, DeviceSnapshot, DeviceState
from tests.conftest import make_shim

ADB_HEADER = "List of devices attached"


def _on_path(monkeypatch: pytest.MonkeyPatch, shim_root: Path) -> None:
    monkeypatch.setenv("PATH", f"{shim_root}:{os.environ['PATH']}")


def test_probe_absent(monkeypatch: pytest.MonkeyPatch, shim_root: Path) -> None:
    make_shim(shim_root, "fastboot", "#!/bin/sh\nexit 0\n")
    make_shim(shim_root, "adb", "#!/bin/sh\nexit 0\n")
    _on_path(monkeypatch, shim_root)
    snap = DeviceProbe().probe()
    assert snap.state is DeviceState.ABSENT
    assert not snap


def test_probe_fastboot(monkeypatch: pytest.MonkeyPatch, shim_root: Path) -> None:
    make_shim(
        shim_root,
        "fastboot",
        "#!/bin/sh\n"
        'if [ "$1" = "devices" ]; then echo "SERIAL1 fastboot"; fi\n'
        'if [ "$1" = "getvar" ]; then echo "(bootloader) product: bangkk"; fi\n',
    )
    make_shim(shim_root, "adb", "#!/bin/sh\nexit 0\n")
    _on_path(monkeypatch, shim_root)
    snap = DeviceProbe().probe()
    assert snap.state is DeviceState.FASTBOOT
    assert snap.serial == "SERIAL1"
    assert snap.product == "bangkk"
    assert snap


def test_probe_registered_rejects_wrong_serial(
    monkeypatch: pytest.MonkeyPatch, shim_root: Path
) -> None:
    make_shim(
        shim_root,
        "fastboot",
        "#!/bin/sh\n"
        'if [ "$1" = "devices" ]; then echo "SERIAL1 fastboot"; fi\n'
        'if [ "$1" = "getvar" ]; then echo "(bootloader) product: bangkk"; fi\n',
    )
    make_shim(shim_root, "adb", "#!/bin/sh\nexit 0\n")
    _on_path(monkeypatch, shim_root)
    snap = DeviceProbe(registered_serial="ZY32HTHCBZ").probe()
    assert snap.state is DeviceState.WRONG_SERIAL
    assert snap.serial == "SERIAL1"
    assert not snap


def test_probe_registered_accepts_matching_serial(
    monkeypatch: pytest.MonkeyPatch, shim_root: Path
) -> None:
    make_shim(
        shim_root,
        "fastboot",
        "#!/bin/sh\n"
        'if [ "$1" = "devices" ]; then echo "ZY32HTHCBZ fastboot"; fi\n'
        'if [ "$1" = "getvar" ]; then echo "(bootloader) product: bangkk"; fi\n',
    )
    make_shim(shim_root, "adb", "#!/bin/sh\nexit 0\n")
    _on_path(monkeypatch, shim_root)
    snap = DeviceProbe(registered_serial="ZY32HTHCBZ").probe()
    assert snap.state is DeviceState.FASTBOOT
    assert snap.serial == "ZY32HTHCBZ"
    assert snap
    make_shim(shim_root, "fastboot", "#!/bin/sh\necho 'SERIAL1 fastbootd'\n")
    make_shim(shim_root, "adb", "#!/bin/sh\nexit 0\n")
    _on_path(monkeypatch, shim_root)
    snap = DeviceProbe().probe()
    assert snap.state is DeviceState.FASTBOOTD


def test_probe_unregistered_when_serial_not_in_allowlist(
    monkeypatch: pytest.MonkeyPatch, shim_root: Path
) -> None:
    make_shim(
        shim_root,
        "fastboot",
        "#!/bin/sh\n"
        'if [ "$1" = "devices" ]; then echo "SERIAL1 fastboot"; fi\n'
        'if [ "$1" = "getvar" ]; then echo "(bootloader) product: bangkk"; fi\n',
    )
    make_shim(shim_root, "adb", "#!/bin/sh\nexit 0\n")
    _on_path(monkeypatch, shim_root)
    snap = DeviceProbe(registered_serials={"ZY32HTHCBZ"}).probe()
    assert snap.state is DeviceState.UNREGISTERED
    assert snap.serial == "SERIAL1"
    assert snap  # UNREGISTERED stays truthy so the wizard's confirm path can proceed


def test_probe_registered_serial_in_allowlist_accepted(
    monkeypatch: pytest.MonkeyPatch, shim_root: Path
) -> None:
    make_shim(
        shim_root,
        "fastboot",
        "#!/bin/sh\n"
        'if [ "$1" = "devices" ]; then echo "ZY32HTHCBZ fastboot"; fi\n'
        'if [ "$1" = "getvar" ]; then echo "(bootloader) product: bangkk"; fi\n',
    )
    make_shim(shim_root, "adb", "#!/bin/sh\nexit 0\n")
    _on_path(monkeypatch, shim_root)
    snap = DeviceProbe(registered_serials={"ZY32HTHCBZ"}).probe()
    assert snap.state is DeviceState.FASTBOOT
    assert snap.serial == "ZY32HTHCBZ"
    assert snap


def test_probe_os(monkeypatch: pytest.MonkeyPatch, shim_root: Path) -> None:
    make_shim(shim_root, "fastboot", "#!/bin/sh\nexit 0\n")
    make_shim(
        shim_root,
        "adb",
        f"#!/bin/sh\necho \"{ADB_HEADER}\"\necho 'SERIAL1 device'\n",
    )
    _on_path(monkeypatch, shim_root)
    snap = DeviceProbe().probe()
    assert snap.state is DeviceState.OS
    assert snap.serial == "SERIAL1"


def test_probe_unauthorized(monkeypatch: pytest.MonkeyPatch, shim_root: Path) -> None:
    make_shim(shim_root, "fastboot", "#!/bin/sh\nexit 0\n")
    make_shim(
        shim_root,
        "adb",
        f"#!/bin/sh\necho \"{ADB_HEADER}\"\necho 'SERIAL1 unauthorized'\n",
    )
    _on_path(monkeypatch, shim_root)
    snap = DeviceProbe().probe()
    assert snap.state is DeviceState.UNAUTHORIZED


def test_probe_ambiguous_without_serial(monkeypatch: pytest.MonkeyPatch, shim_root: Path) -> None:
    make_shim(shim_root, "fastboot", "#!/bin/sh\nexit 0\n")
    make_shim(
        shim_root,
        "adb",
        f"#!/bin/sh\necho \"{ADB_HEADER}\"\necho 'SERIAL1 device'\necho 'SERIAL2 device'\n",
    )
    _on_path(monkeypatch, shim_root)
    snap = DeviceProbe().probe()
    assert snap.state is DeviceState.AMBIGUOUS
    assert snap.serials == ["SERIAL1", "SERIAL2"]
    assert not snap


def test_probe_serial_filter_resolves_ambiguity(
    monkeypatch: pytest.MonkeyPatch, shim_root: Path
) -> None:
    make_shim(shim_root, "fastboot", "#!/bin/sh\nexit 0\n")
    make_shim(
        shim_root,
        "adb",
        f"#!/bin/sh\necho \"{ADB_HEADER}\"\necho 'SERIAL1 device'\necho 'SERIAL2 device'\n",
    )
    _on_path(monkeypatch, shim_root)
    snap = DeviceProbe(serial="SERIAL1").probe()
    assert snap.state is DeviceState.OS
    assert snap.serial == "SERIAL1"


def test_getvar_strict_key_no_substring_match(
    monkeypatch: pytest.MonkeyPatch, shim_root: Path
) -> None:
    # Shim answers getvar with a *different* key than requested.
    make_shim(
        shim_root,
        "fastboot",
        '#!/bin/sh\nif [ "$1" = "getvar" ]; then echo "(bootloader) version-bootloader: 2"; fi\n',
    )
    make_shim(shim_root, "adb", "#!/bin/sh\nexit 0\n")
    _on_path(monkeypatch, shim_root)
    probe = DeviceProbe()
    assert probe.fb_product() is None  # key "product" absent -> no fuzzy match
    assert probe.rollback_index() == 2  # fallback key found exactly


def test_unlocked_via_securestate(monkeypatch: pytest.MonkeyPatch, shim_root: Path) -> None:
    make_shim(
        shim_root,
        "fastboot",
        "#!/bin/sh\n"
        'if [ "$1" = "getvar" ]; then echo "(bootloader) securestate: flashing_unlocked"; fi\n',
    )
    make_shim(shim_root, "adb", "#!/bin/sh\nexit 0\n")
    _on_path(monkeypatch, shim_root)
    assert DeviceProbe().unlocked() is True


def test_unlocked_falls_back_to_unlocked_key(
    monkeypatch: pytest.MonkeyPatch, shim_root: Path
) -> None:
    make_shim(
        shim_root,
        "fastboot",
        '#!/bin/sh\nif [ "$2" = "unlocked" ]; then echo "(bootloader) unlocked: yes"; fi\n',
    )
    make_shim(shim_root, "adb", "#!/bin/sh\nexit 0\n")
    _on_path(monkeypatch, shim_root)
    assert DeviceProbe().unlocked() is True


def test_rollback_index_from_rollback_key(monkeypatch: pytest.MonkeyPatch, shim_root: Path) -> None:
    make_shim(
        shim_root,
        "fastboot",
        "#!/bin/sh\n"
        'if [ "$2" = "rollback_index" ]; then echo "(bootloader) rollback_index: 3"; fi\n',
    )
    make_shim(shim_root, "adb", "#!/bin/sh\nexit 0\n")
    _on_path(monkeypatch, shim_root)
    assert DeviceProbe().rollback_index() == 3


def test_bool_only_false_for_absent_and_ambiguous() -> None:
    snap = DeviceSnapshot(DeviceState.ABSENT, None, None, None, None)
    assert not snap
    snap = DeviceSnapshot(DeviceState.AMBIGUOUS, None, None, None, None, serials=["A", "B"])
    assert not snap


def test_adb_product_reads_getprop(monkeypatch: pytest.MonkeyPatch, shim_root: Path) -> None:
    """OS-state probe resolves product from `adb getprop ro.product.device`."""
    make_shim(shim_root, "fastboot", "#!/bin/sh\nexit 0\n")
    make_shim(
        shim_root,
        "adb",
        "#!/bin/sh\n"
        f'if [ "$1" = "devices" ]; then echo "{ADB_HEADER}"; echo "SERIAL1 device"; fi\n'
        'if [ "$4" = "getprop" ] && [ "$5" = "ro.product.device" ]; then echo "bangkk"; fi\n',
    )
    _on_path(monkeypatch, shim_root)
    snap = DeviceProbe().probe()
    assert snap.state is DeviceState.OS
    assert snap.product == "bangkk"


def test_adb_product_none_when_getprop_empty(
    monkeypatch: pytest.MonkeyPatch, shim_root: Path
) -> None:
    make_shim(shim_root, "fastboot", "#!/bin/sh\nexit 0\n")
    make_shim(shim_root, "adb", "#!/bin/sh\nexit 0\n")
    _on_path(monkeypatch, shim_root)
    assert DeviceProbe()._adb_product("SERIAL1") is None
