"""Model registry loader for holi-frp.

Loads ``holifrp/models.yaml`` (the per-device registry built from
records/COVERAGE.md) and exposes lookup by codename / model and tier routing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

_REGISTRY_DEFAULT = Path(__file__).with_name("models.yaml")

# CID values that the Motorola portal will accept for bootloader unlock.
UNLOCKABLE_CIDS = [
    "0x0000",
    "0x0003",
    "0x0007",
    "0x0009",
    "0x000B",
    "0x000C",
    "0x000D",
    "0x000E",
    "0x0014",
    "0x0015",
    "0x0032",
    "0x00DE",
]

# Humanized tier descriptions, mirrored from records/COVERAGE.md.
TIER_LABELS = {
    1: "Full service: UEFI MBM-3.x-uefi, virtual A/B, unlockable CID",
    2: "Stock-only: legacy aboot, non-virtual A/B (FRP-clear via reflash only)",
    3: "Not serviceable: pre-2020 legacy, age-gated off the portal",
    4: "Trap: MTK/Unisoc/ODM or US-carrier SKU - decline (Tier C)",
}


@dataclass
class ModelSpec:
    """One device entry from the registry."""

    codename: str
    tier: int
    models: list[str] = field(default_factory=list)
    marketing: str = ""
    soc: str = ""
    boot: str = ""
    layout: str = ""
    bootloader_family: str = ""
    unlock_flow: str = ""
    region_fw_url_prefix: str = ""
    regions: list[str] = field(default_factory=list)
    erase_list_on_reflash: list[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, codename: str, d: dict[str, Any]) -> ModelSpec:
        return cls(
            codename=codename,
            tier=int(d.get("tier", 0)),
            models=list(d.get("models", []) or []),
            marketing=str(d.get("marketing", "")),
            soc=str(d.get("soc", "")),
            boot=str(d.get("boot", "")),
            layout=str(d.get("layout", "")),
            bootloader_family=str(d.get("bootloader_family", "")),
            unlock_flow=str(d.get("unlock_flow", "")),
            region_fw_url_prefix=str(d.get("region_fw_url_prefix", "")),
            regions=list(d.get("regions", []) or []),
            erase_list_on_reflash=list(d.get("erase_list_on_reflash", []) or []),
            raw=d,
        )

    @property
    def tier_label(self) -> str:
        return TIER_LABELS.get(self.tier, f"Tier {self.tier}")


class Registry:
    """Loaded per-device registry with lookup helpers."""

    def __init__(self, path: str | Path | None = None) -> None:
        path = Path(path) if path else _REGISTRY_DEFAULT
        with path.open("r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
        self.data: dict[str, Any] = data
        self.unlockable_cids: list[str] = [
            self._cid_str(c) for c in (data.get("UNLOCKABLE_CIDS", UNLOCKABLE_CIDS) or [])
        ]
        self.registered_serials: set[str] = {
            str(s).strip() for s in (data.get("registered_serials", []) or [])
        }
        self.tiers: dict[str, Any] = data.get("tiers", {}) or {}
        self.models: dict[str, ModelSpec] = {
            codename: ModelSpec.from_dict(codename, d)
            for codename, d in (data.get("models", {}) or {}).items()
        }

    def by_codename(self, codename: str) -> ModelSpec | None:
        return self.models.get(codename.lower())

    def by_model(self, model: str) -> ModelSpec | None:
        model = model.lower()
        for spec in self.models.values():
            if model in [m.lower() for m in spec.models]:
                return spec
        return None

    def by_serial_or_product(self, product: str | None) -> ModelSpec | None:
        """Attempt a best-effort model lookup from a fastboot product string."""
        if not product:
            return None
        p = product.lower()
        # Product is usually the codename exactly (e.g. 'bangkk').
        # Exact match only to avoid misrouting.
        if p in self.models:
            return self.models[p]
        return None

    def cid_unlockable(self, cid: str | int) -> bool:
        """True if the given CID (string ``0x0032`` or int) is unlockable."""
        target = self._cid_str(cid)
        return target in self.unlockable_cids

    @staticmethod
    def _cid_str(cid: str | int) -> str:
        """Normalize a CID to canonical lowercase hex string ``0x###``."""
        if isinstance(cid, int):
            return f"0x{cid:04x}"
        c = str(cid).strip().lower()
        digits = c[2:] if c.startswith("0x") else c
        try:
            return f"0x{int(digits, 16):04x}"
        except ValueError:
            return f"0x{c}"

    def serviceable(self, spec: ModelSpec | None) -> bool:
        return spec is not None and spec.tier in (1, 2)

    def serial_registered(self, serial: str) -> bool:
        """True if the given serial is on the registered-unit allowlist."""
        return serial in self.registered_serials
