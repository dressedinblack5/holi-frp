"""Registry loading + model routing tests (highest regression risk)."""

from __future__ import annotations

from holifrp.registry import UNLOCKABLE_CIDS, ModelSpec, Registry


def test_registry_loads_all_models(registry: Registry) -> None:
    assert len(registry.models) >= 40
    # Spot-check the flagship entry is present and sane.
    bangkk = registry.by_codename("bangkk")
    assert bangkk is not None
    assert bangkk.tier == 1
    assert "XT2347-1" in bangkk.models


def test_no_model_entries_are_empty(registry: Registry) -> None:
    for spec in registry.models.values():
        assert spec.codename, "every entry needs a codename"
        assert spec.tier in (0, 1, 2, 3, 4), f"bad tier for {spec.codename}"


def test_by_codename_is_case_insensitive(registry: Registry) -> None:
    assert registry.by_codename("BANGKK") is registry.by_codename("bangkk")


def test_by_model_lookup(registry: Registry) -> None:
    assert registry.by_model("XT2347-1") is not None


def test_cid_0032_unlockable(registry: Registry) -> None:
    assert registry.cid_unlockable("0x0032") is True


def test_cid_0033_carrier_locked_ineligible(registry: Registry) -> None:
    # Cricket-style carrier lock -> must NOT be unlockable.
    assert registry.cid_unlockable(0x0033) is False


def test_cid_int_normalization(registry: Registry) -> None:
    assert registry._cid_str(0x0032) == "0x0032"
    assert registry._cid_str("0032") == "0x0032"
    assert registry._cid_str("0X000B") == "0x000b"


def test_all_unlockable_cids_are_present(registry: Registry) -> None:
    normalized = {c.lower() for c in UNLOCKABLE_CIDS}
    loaded = {c.lower() for c in registry.unlockable_cids}
    assert normalized <= loaded


def test_serviceable_tiers(registry: Registry) -> None:
    assert registry.serviceable(registry.by_codename("bangkk")) is True  # tier 1
    assert registry.serviceable(registry.by_codename("devonn_us")) is True  # tier 2
    assert registry.serviceable(registry.by_codename("manila")) is False  # tier 4 trap


def test_by_serial_or_product_exact(registry: Registry) -> None:
    spec = registry.by_serial_or_product("bangkk")
    assert spec is not None and spec.codename == "bangkk"


def test_by_serial_or_product_unknown(registry: Registry) -> None:
    assert registry.by_serial_or_product(None) is None
    assert registry.by_serial_or_product("definitely-not-a-model") is None


def test_model_spec_tier_label(registry: Registry) -> None:
    t1 = registry.by_codename("bangkk")
    assert t1 is not None and "Full service" in t1.tier_label


def test_from_dict_roundtrip() -> None:
    spec = ModelSpec.from_dict("t", {"tier": 2, "models": ["XT123"], "raw_kept": "yes"})
    assert spec.tier == 2
    assert spec.models == ["XT123"]
    assert spec.raw["raw_kept"] == "yes"
