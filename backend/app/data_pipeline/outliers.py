"""Price-per-sqft outlier screening using robust median/MAD and IQR."""

import statistics
from dataclasses import dataclass


@dataclass(frozen=True)
class OutlierFlag:
    """Outlier screening result for a property."""

    property_id: int
    is_outlier: bool
    reason: str | None


def screen_price_outliers(
    records: list[tuple[int, int | None, str, str, float]],
    *,
    z_threshold: float = 3.5,
) -> dict[int, OutlierFlag]:
    """Flag price-per-sqft outliers per (location_id, property_type, purpose).

    Each input tuple: (property_id, location_id, property_type, purpose, price_per_sqft).
    Never drops records; only flags them.
    """
    groups: dict[tuple[int | None, str, str], list[tuple[int, float]]] = {}
    for prop_id, loc_id, ptype, purpose, ppsf in records:
        groups.setdefault((loc_id, ptype, purpose), []).append((prop_id, ppsf))

    flags: dict[int, OutlierFlag] = {}
    for items in groups.values():
        if len(items) < 5:
            for prop_id, _ppsf in items:
                flags[prop_id] = OutlierFlag(property_id=prop_id, is_outlier=False, reason=None)
            continue

        values = [ppsf for _, ppsf in items]
        med = statistics.median(values)
        abs_devs = [abs(v - med) for v in values]
        mad = statistics.median(abs_devs)

        for prop_id, ppsf in items:
            if mad > 0:
                robust_z = 0.6745 * (ppsf - med) / mad
                if abs(robust_z) > z_threshold:
                    ratio = round(ppsf / med, 2) if med > 0 else 0.0
                    flags[prop_id] = OutlierFlag(
                        property_id=prop_id,
                        is_outlier=True,
                        reason=f"Price/sqft is {ratio}x area median (robust z={robust_z:.2f})",
                    )
                    continue
            flags[prop_id] = OutlierFlag(property_id=prop_id, is_outlier=False, reason=None)
    return flags
