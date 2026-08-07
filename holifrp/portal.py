"""Motorola unlock-portal helpers for holi-frp.

Assembles the unlock-data string from ``fastboot oem get_unlock_data``,
builds the Motorola portal unlock URL (which the user opens/submits in their
own browser), and prompts for the emailed unlock key.

No browser automation, no cookie capture: the user logs in manually and pastes
the 20-character UNIQUE_KEY back here.
"""

from __future__ import annotations

import re

# Portal endpoints (from records/PLAYBOOK + live research, b10).
ELIGIBILITY_URL = (
    "https://en-us.support.motorola.com/cc/productRegistration/verifyPhone/{line1}/{line4}/{line3}/"
)
UNLOCK_URL = (
    "https://en-us.support.motorola.com/cc/productRegistration/unlockPhone/"
    "{line1}/{line4}/{line3}/?rad=Yes"
)

UNIQUE_KEY_PATTERN = re.compile(r"^[A-Z0-9]{20}$")
_SCRUB = re.compile(r"^(\(bootloader\)|INFO)\s*", re.IGNORECASE)


def scrub_fragment(line: str) -> str:
    """Strip Motorola bootloader / INFO prefixes from a get_unlock_data line."""
    return _SCRUB.sub("", line).replace(" ", "").strip()


def assemble_unlock_data(fragments: list[str]) -> str:
    """Joins the 5 fragment lines into the canonical '#'-separated string.

    From ``fastboot oem get_unlock_data``; each line is a hex fragment.
    """
    return "#".join(scrub_fragment(f) for f in fragments if scrub_fragment(f))


def split_unlock_data(unlock_data: str) -> tuple[str, str, str]:
    """Returns (line1, line3, line4) from the assembled unlock string.

    line1 = IMEI (16 hex, A-padded), line3 = bootloader hash (40 hex),
    line4 = processor UID (32 hex). The URL uses line1/line4/line3 order.
    """
    parts = unlock_data.split("#")
    if len(parts) < 4:
        raise ValueError(
            "Unlock data must have at least 4 '#'-separated fragments "
            f"(got {len(parts)}). Try `fastboot oem get_unlock_data` again."
        )
    line1 = parts[0]
    line3 = parts[2]
    line4 = parts[3]
    return line1, line3, line4


def build_unlock_url(unlock_data: str) -> str:
    """Build the portal unlock URL for the user to submit in their browser."""
    line1, line3, line4 = split_unlock_data(unlock_data)
    return UNLOCK_URL.format(line1=line1, line4=line4, line3=line3)


def build_eligibility_url(unlock_data: str) -> str:
    """Build the portal eligibility-check URL (no auth, returns 'Not qualified')."""
    line1, line3, line4 = split_unlock_data(unlock_data)
    return ELIGIBILITY_URL.format(line1=line1, line4=line4, line3=line3)


def is_valid_key(key: str) -> bool:
    """True for a plausible Motorola UNIQUE_KEY: exactly 20 uppercase alnum."""
    if not key:
        return False
    return UNIQUE_KEY_PATTERN.match(key) is not None
