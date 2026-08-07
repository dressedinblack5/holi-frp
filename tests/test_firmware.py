"""Firmware checksum verification tests (the new safety module)."""

from __future__ import annotations

from pathlib import Path

from holifrp.firmware import (
    find_manifest,
    make_manifest,
    sha256_file,
    verify_firmware_checksums,
)


def _build_fw_dir(tmp_path: Path) -> Path:
    d = tmp_path / "fw"
    d.mkdir()
    (d / "gpt.bin").write_bytes(b"GPTDATA")
    (d / "bootloader.img").write_bytes(b"LOADER")
    return d


def test_sha256_file_matches_hashlib(tmp_path: Path) -> None:
    p = tmp_path / "blob"
    p.write_bytes(b"hello firmware")
    import hashlib

    assert sha256_file(p) == hashlib.sha256(b"hello firmware").hexdigest()


def test_make_manifest_then_verify_ok(tmp_path: Path) -> None:
    d = _build_fw_dir(tmp_path)
    manifest = make_manifest(d, ["gpt.bin", "bootloader.img"])
    assert manifest is not None and manifest.is_file()

    report = verify_firmware_checksums(d)
    assert report.ok is True
    assert set(report.checked) == {"gpt.bin", "bootloader.img"}
    assert report.failed == []
    assert report.missing_from_disk == []


def test_verify_detects_tamper(tmp_path: Path) -> None:
    d = _build_fw_dir(tmp_path)
    manifest = make_manifest(d, ["gpt.bin", "bootloader.img"])
    assert manifest is not None
    # Tamper with one image after manifesting.
    (d / "gpt.bin").write_bytes(b"TAMPERED!!")
    report = verify_firmware_checksums(d)
    assert report.ok is False
    assert report.failed == ["gpt.bin"]


def test_verify_reports_missing_file(tmp_path: Path) -> None:
    d = _build_fw_dir(tmp_path)
    # Hand-write a manifest listing a file that does not exist on disk.
    (d / "checksums.txt").write_text(
        f"{sha256_file(d / 'gpt.bin')}  gpt.bin\n"
        f"{sha256_file(d / 'bootloader.img')}  bootloader.img\n"
        "0" * 64 + "  vbmeta.img\n",
        encoding="utf-8",
    )
    report = verify_firmware_checksums(d)
    assert report.missing_from_disk == ["vbmeta.img"]
    assert report.ok is False


def test_verify_no_manifest_flag(tmp_path: Path) -> None:
    d = _build_fw_dir(tmp_path)
    assert find_manifest(d) is None
    report = verify_firmware_checksums(d)
    assert report.no_manifest is True
    assert report.ok is False


def test_make_manifest_none_for_missing_dir(tmp_path: Path) -> None:
    assert make_manifest(tmp_path / "nope", ["x.img"]) is None
