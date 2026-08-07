"""Shared pytest fixtures for the holi-frp test suite."""

from __future__ import annotations

from pathlib import Path

import pytest

from holifrp.registry import Registry


@pytest.fixture(scope="session")
def registry() -> Registry:
    """The bundled 87-model registry, loaded once per session."""
    return Registry()


@pytest.fixture
def shim_root(tmp_path: Path) -> Path:
    """A tmp dir to plant fake adb/fastboot shim executables in."""
    return tmp_path


def make_shim(shim_root: Path, name: str, body: str) -> Path:
    """Write a shell shim script and make it executable."""
    path = shim_root / name
    path.write_text(body, encoding="utf-8")
    path.chmod(0o755)
    return path
