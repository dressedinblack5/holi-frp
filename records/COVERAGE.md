# Motorola FRP-Recovery Workflow — Model Coverage Map (Aug 2026)

Workflow gate = **unlockable CID** (0x0000 0x0003 0x0007 0x0009 0x000B 0x000C 0x000D 0x000E
0x0014 0x0015 0x0032 0x00DE) **+** UEFI bootloader **+** virtual-A/B **+** fastboot partition
flashing. Modern Qualcomm Motorola (g3x-series / 2021+) report CID `0x0032` or `0x0000`
→ unlockable. Devices older than ~2019 are age-gated off the portal and/or legacy-aboot
→ NOT serviceable by this flow.

---

## TIER 1 — FULL FIT (UEFI + virtual-A/B + unlockable → exact bangkk workflow works)

| Codename | Marketing | SoC | Family | Boot | Unlock | Lineage | FRP via flow |
|---|---|---|---|---|---|---|---|
| bangkk | moto g84 5G (XT2347-1/-2) | SM6375 SD695 | holi | UEFI vA/B | 0x0032 | official A16 | YES |
| fogos | moto g34 5G / g45 5G | SM6375 / SM6375-AC | holi | UEFI vA/B | 0x0032 | official A16 | YES |
| fogo | moto g 5G 2024 | SM4375 SD4Gen1 | holi | UEFI vA/B | 0x0032 | official A16 | YES |
| rhodep | moto g82 5G | SM6375 | holi | UEFI vA/B | 0x0032 | official A16 | YES |
| miami | edge 30 neo | SM6375 | holi | UEFI vA/B | 0x0032 | official A16 | YES |
| milanf | moto g stylus 5G 2022 | SM6375 | holi | UEFI vA/B | 0x0032 | official A16 | YES |
| denver/ossaka | moto g stylus 5G 2021 | SM4350 SD480 | holi | UEFI vA/B | 0x0032 | official A16 | YES |
| ibiza | moto g50 | SM4350 | holi | UEFI vA/B | 0x0032 | official A16 | YES |
| cancunf | moto g54 5G | SM6375 | holi | UEFI vA/B | 0x0032 | unofficial | YES |
| corfur | moto g71 5G | SM6375 | holi | UEFI vA/B | 0x0032 | unofficial | YES |
| rhodei | moto g62 5G | SM6375 | holi | UEFI vA/B | 0x0032 | unofficial | YES |
| penang | moto g53 | SM4350 | holi | UEFI vA/B | 0x0032 | unofficial | YES |
| devon | moto g32 | SM6225 SD680 | khaje | UEFI vA/B | 0x0032 | official A16 | YES |
| hawao | moto g42 | SM6225 | khaje | UEFI vA/B | 0x0032 | official A16 | YES |
| rhode | moto g52 | SM6225 | khaje | UEFI vA/B | 0x0032 | official A16 | YES |
| berlna | edge 2021 | SM7325 SD778G | lahaina | UEFI vA/B | 0x0032 | official A16 | YES |
| dubai | edge 30 | SM7325-AE | lahaina | UEFI vA/B | 0x0032 | official A16 | YES |
| genevn | g stylus 5G 2023 | SM6450 SD6G1 | — | UEFI vA/B | 0x0032 | official A16 | YES |
| avatrn | edge 2024 | SM7435 | — | UEFI vA/B | 0x0032 | official A16 | YES |
| nio | edge s / g100 | SM8250-AC | flagship | UEFI vA/B | 0x0032 | official A14 | YES |
| xpeng | moto g200 | SM8350-AC | flagship | UEFI vA/B | 0x0032 | official A14 | YES |
| tundra | edge 30 fusion | SM8350-AC | flagship | UEFI vA/B | 0x0032 | official | YES |
| eqs | edge 30 ultra | SM8475 | flagship | UEFI vA/B | 0x0032 | official A15 | YES |
| bronco | ThinkPhone | SM8475 | flagship | UEFI vA/B | 0x0032 | official A16 | YES |
| rtwo | edge 40 pro | SM8550 8Gen2 | flagship | UEFI vA/B | 0x0032 | official A14 | YES |

## TIER 2 — Partial fit (unlockable + fastboot, but legacy aboot / non-virtual A/B; stock-reflash FRP-clear only, different reflash SOP)

| Codename | Marketing | SoC | Platform | Boot | FRP via flow |
|---|---|---|---|---|---|
| guamp | moto g9 play | SM6115 SD662 | bengal | legacy aboot A/B | stock-reflash only |
| cebu | moto g9 power | SM6115 | bengal | legacy aboot A/B | stock-reflash only |
| borneo | moto g power 2021 | SM6115 | bengal | legacy aboot A/B | stock-reflash only |
| capri | moto g10 | SM6115 | bengal | legacy aboot A/B | stock-reflash only |
| caprip | moto g30 | SM6115 | bengal | legacy aboot A/B | stock-reflash only |
| guam | moto e7 plus | SM4250 | bengal | legacy aboot A/B | stock-reflash only |
| kiev | moto g 5G / one 5G ace | SM7225 | lagoon | legacy aboot A/B | stock-reflash only |
| nairo | moto g 5G plus / one 5G | SM7250 | lagoon | legacy aboot A/B | stock-reflash only |

## TIER 3 — Lineage-listed but NOT this workflow (2013-19, legacy, age-gated/portal-removed)
defy2021/lamu(MTK), DROID/Photon 2012, edge2019, edge20, moto e 2013-15, e5plus,
moto g 2013-15, g4/g5/g6/g7 (empty), moto x, x4, moto z/z2/z3, one action/vision/zoom/power.

## TIER 4 — TRAPS (look easy, NOT unlockable — auto Tier C)
- **lamu (g15/g15 power/g05)** — **MTK Helio G81** though it has official LineageOS → NOT unlockable, waste of time.
- Unisoc: g13, g23, g24, g24 power, e13/e14 — never unlockable.
- MTK ODM: g22, e7 (all one e-series) — not unlockable.
- **US carrier SKUs** (Verizon/AT&T/Tracfone/Cricket) of g54/g34/g82/g stylus — CID NOT in unlockable set.

## Shop takeaway
- Highest-volume walk-ins, identical SOP to bangkk: g54(cancunf), g34/g45(fogos), g84(bangkk), g82(rhodep), g32/g42/g52(devon/hawao/rhode), g 5G 2024(fogo), edge 30 neo(prob).
- Tier1 = UEFI MBM-3.x-uefi virtual-A/B (fastbootd). Tier2 = legacy aboot non-virtual A/B (separate recovery partition; older flash). Do NOT mix procedures.
- CID 0x0032 dominates the whole 2021+ Qualcomm lineup.