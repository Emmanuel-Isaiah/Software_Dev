"""KPI calculations.

Kept as plain functions over model objects so they can be unit-tested without
HTTP, and so the definitions live in one place.
"""

from collections import defaultdict
from collections.abc import Iterable
from datetime import date

from .models import Shipment
from .schemas import CarrierKpi


def status_of(s: Shipment, today: date) -> str:
    if s.delivered_on:
        return "delivered_on_time" if s.delivered_on <= s.promised_on else "delivered_late"
    return "late" if today > s.promised_on else "in_transit"


def summarize(label: str, shipments: list[Shipment], today: date) -> CarrierKpi:
    delivered = [s for s in shipments if s.delivered_on]
    on_time = sum(1 for s in delivered if s.delivered_on <= s.promised_on)
    transit = [(s.delivered_on - s.shipped_on).days for s in delivered]
    return CarrierKpi(
        carrier=label,
        shipments=len(shipments),
        delivered=len(delivered),
        on_time_rate=round(on_time / len(delivered), 4) if delivered else None,
        avg_transit_days=round(sum(transit) / len(transit), 2) if transit else None,
        late_open=sum(1 for s in shipments if not s.delivered_on and today > s.promised_on),
    )


def by_carrier(shipments: Iterable[Shipment], today: date) -> tuple[CarrierKpi, list[CarrierKpi]]:
    groups: dict[str, list[Shipment]] = defaultdict(list)
    everything: list[Shipment] = []
    for s in shipments:
        groups[s.carrier].append(s)
        everything.append(s)
    rows = [summarize(c, g, today) for c, g in sorted(groups.items())]
    return summarize("ALL", everything, today), rows
