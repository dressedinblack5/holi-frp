"""Portal helpers: unlock-data assembly, URL building, key validation."""

from __future__ import annotations

import pytest

from holifrp.portal import (
    assemble_unlock_data,
    build_eligibility_url,
    build_unlock_url,
    is_valid_key,
    scrub_fragment,
    split_unlock_data,
)

FRAGMENTS = [
    "(bootloader) 0000000000000000",
    "(bootloader) 1111",
    "(bootloader) 2222222222222222222222222222222222222222",
    "(bootloader) 33333333333333333333333333333333",
    "(bootloader) 4444",
]


def test_scrub_fragment_strips_prefix() -> None:
    assert scrub_fragment("(bootloader) 1111") == "1111"
    assert scrub_fragment("INFO 2222") == "2222"


def test_assemble_joins_with_hash() -> None:
    assert assemble_unlock_data(FRAGMENTS).startswith("0000000000000000#1111#")


def test_split_returns_line1_line3_line4() -> None:
    data = assemble_unlock_data(FRAGMENTS)
    line1, line3, line4 = split_unlock_data(data)
    assert line1 == "0000000000000000"
    assert line3 == "2" * 40
    assert line4 == "3" * 32


def test_split_raises_on_too_few() -> None:
    with pytest.raises(ValueError):
        split_unlock_data("only#two")


def test_build_unlock_url_matches_template() -> None:
    data = assemble_unlock_data(FRAGMENTS)
    url = build_unlock_url(data)
    assert url.startswith("https://en-us.support.motorola.com/cc/productRegistration/unlockPhone/")
    assert "?rad=Yes" in url


def test_build_eligibility_url() -> None:
    data = assemble_unlock_data(FRAGMENTS)
    url = build_eligibility_url(data)
    assert "verifyPhone/" in url


@pytest.mark.parametrize(
    "key,expected",
    [
        ("ABCDEFGHIJ1234567890", True),  # 20 alnum
        ("abc", False),  # too short
        ("A" * 21, False),  # too long
        ("A" * 19 + "-", False),  # non-alnum
        ("", False),  # empty
    ],
)
def test_is_valid_key(key: str, expected: bool) -> None:
    assert is_valid_key(key) is expected
