"""Firmware integrity helpers for holi-frp.

Verifies downloaded stock-firmware images against a ``checksums.txt`` manifest
(SHA-256, one ``<hash>  <filename>`` per line, as produced by ``sha256sum``)
before any flash is printed as safe. A truncated ``gpt.bin`` / ``bootloader``
image is a hard-brick vector, so this check is mandatory, not advisory.
"""

from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

_MANIFEST_NAMES = ("checksums.txt", "sha256sums.txt", "sha256.txt")


def _safe_resolve(base: Path, target: Path) -> Path:
    """Resolve target against base, ensuring it doesn't escape base directory.

    Raises:
        ValueError: If target escapes base or is a symlink.
    """
    base = base.resolve()
    # Check for symlinks in the target path before resolving
    # We need to check each component since resolve() follows symlinks
    target_abs = target.absolute()
    for part in target_abs.parents:
        if part.is_symlink():
            raise ValueError(f"Symlinks not allowed in path: {part}")
    if target_abs.is_symlink():
        raise ValueError(f"Symlinks not allowed: {target_abs}")

    target = target.resolve()
    try:
        target.relative_to(base)
    except ValueError:
        raise ValueError(f"Path {target} escapes base directory {base}") from None
    return target


def _validate_filename(name: str) -> str:
    """Validate that name is a simple filename without path traversal.

    Raises:
        ValueError: If name contains path separators or '..' components.
    """
    if name != Path(name).name:
        raise ValueError(f"Invalid filename (contains path separators): {name}")
    if ".." in Path(name).parts:
        raise ValueError(f"Invalid filename (contains '..'): {name}")
    return name


@dataclass
class ChecksumReport:
    """Result of verifying one firmware directory against its manifest."""

    dir: Path
    manifest: Path | None = None
    checked: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    missing_from_disk: list[str] = field(default_factory=list)
    no_manifest: bool = False

    @property
    def ok(self) -> bool:
        return self.manifest is not None and not self.failed and not self.missing_from_disk


def sha256_file(path: Path) -> str:
    """Return lowercase hex SHA-256 of ``path`` (streamed, memory-safe)."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def find_manifest(fw_dir: Path) -> Path | None:
    """Locate a checksum manifest inside ``fw_dir``, or None."""
    if not fw_dir.is_dir():
        return None
    for name in _MANIFEST_NAMES:
        cand = fw_dir / name
        if cand.is_file():
            return cand
    return None


def verify_firmware_checksums(fw_dir: Path) -> ChecksumReport:
    """Verify every file listed in ``fw_dir``'s checksum manifest.

    Files listed in the manifest but missing on disk count as failures; files
    on disk but not in the manifest are ignored (they are not flashed).
    """
    fw_dir = _safe_resolve(fw_dir, fw_dir)
    report = ChecksumReport(dir=fw_dir)
    manifest = find_manifest(fw_dir)
    if manifest is None:
        report.no_manifest = True
        return report
    report.manifest = manifest

    expected: dict[str, str] = {}
    for line in manifest.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(maxsplit=1)
        if len(parts) != 2:
            continue
        # sha256sum (text mode) writes "<hash>  <file>"; binary-mode `-b `
        # writes "<hash>  *<file>". Strip an optional leading '*' so binary
        # manifests match disk filenames.
        name = parts[1].strip().lstrip("*")
        _validate_filename(name)
        expected[name] = parts[0].lower()

    for name, want in expected.items():
        path = _safe_resolve(fw_dir, fw_dir / name)
        if not path.is_file():
            report.missing_from_disk.append(name)
            continue
        report.checked.append(name)
        if sha256_file(path) != want:
            report.failed.append(name)
    return report


def make_manifest(fw_dir: Path, images: list[str]) -> Path | None:
    """Generate a checksums.txt manifest for the given images (safe before flash).

    Returns the manifest path, or None if ``fw_dir`` is not a directory.
    """
    fw_dir = _safe_resolve(fw_dir, fw_dir)
    if not fw_dir.is_dir():
        return None
    lines = []
    for img in images:
        _validate_filename(img)
        img_path = _safe_resolve(fw_dir, fw_dir / img)
        lines.append(f"{sha256_file(img_path)}  {img}")
    out = fw_dir / "checksums.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


# --- Rollback index extraction ------------------------------------------------

_ROLLBACK_KEYS = ("rollback_index", "version-boot", "version-bootloader")


def extract_rollback_index_from_flashfile(fw_dir: Path) -> int | None:
    """Parse flashfile.xml for anti-rollback version (rollback_index).

    Motorola flashfile.xml often contains a <step> with operation="getvar"
    and var="rollback_index" (or version-boot/version-bootloader). Returns the
    first integer value found, or None if not present.
    """
    flashfile = fw_dir / "flashfile.xml"
    if not flashfile.is_file():
        return None
    try:
        tree = ET.parse(flashfile)
        root = tree.getroot()
        # Look for <step operation="getvar" var="rollback_index"> or similar
        for step in root.iter("step"):
            op = step.get("operation", "").lower()
            var = step.get("var", "").lower()
            if op == "getvar" and var in _ROLLBACK_KEYS:
                val = step.text or step.get("value", "")
                if val:
                    digits = "".join(c for c in val if c.isdigit())
                    if digits:
                        return int(digits)
        # Also check for <step operation="oem" var="getvar"> patterns
        for step in root.iter("step"):
            op = step.get("operation", "").lower()
            if op == "oem":
                var = step.get("var", "").lower()
                if var in _ROLLBACK_KEYS:
                    val = step.text or step.get("value", "")
                    if val:
                        digits = "".join(c for c in val if c.isdigit())
                        if digits:
                            return int(digits)
    except ET.ParseError:
        pass
    return None


def extract_rollback_index_from_images(fw_dir: Path) -> int | None:
    """Scan firmware image headers for rollback index.

    Some Motorola bootloader images embed the rollback index in their header.
    This is a best-effort scan for known patterns.
    """
    # Common image names that may contain rollback index
    candidate_names = [
        "bootloader.img",
        "bootloader_a.img",
        "bootloader_b.img",
        "modem.img",
        "modem_a.img",
        "modem_b.img",
        "bl.img",
        "abl.img",
        "xbl.img",
        "xbl_a.img",
        "xbl_b.img",
    ]
    for name in candidate_names:
        path = fw_dir / name
        if not path.is_file():
            continue
        try:
            # Read first 4KB of the image to look for rollback index patterns
            data = path.read_bytes()[:4096]
            # Look for patterns like "rollback_index=5" or "version-bootloader=5"
            for key in _ROLLBACK_KEYS:
                pattern = rb"(?i)" + key.encode() + rb"[=:]\s*(\d+)"
                m = re.search(pattern, data)
                if m:
                    return int(m.group(1))
        except OSError:
            continue
    return None


def get_firmware_rollback_index(fw_dir: Path) -> int | None:
    """Get the target rollback index from a firmware directory.

    Tries multiple sources in order of reliability:
    1. flashfile.xml (explicit getvar steps)
    2. Image headers (bootloader/modem)
    3. Returns None if not found
    """
    # Try flashfile.xml first (most reliable)
    idx = extract_rollback_index_from_flashfile(fw_dir)
    if idx is not None:
        return idx
    # Fall back to scanning image headers
    return extract_rollback_index_from_images(fw_dir)
