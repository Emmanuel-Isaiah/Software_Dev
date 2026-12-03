"""Fill the database with realistic sample shipments so /kpis has something to show.

    python -m scripts.seed --count 500
"""

import argparse
import random
from datetime import date, timedelta

from app.db import Base, SessionLocal, engine
from app.models import Shipment

CARRIERS = {"Purolator": (2, 0.88), "Canada Post": (3, 0.82), "UPS": (2, 0.91), "Canpar": (3, 0.78), "FedEx": (2, 0.9)}
CITIES = ["Toronto, ON", "Waterloo, ON", "Kitchener, ON", "Ottawa, ON", "Montreal, QC", "Calgary, AB", "Vancouver, BC", "Halifax, NS"]


def main(count: int, seed: int) -> None:
    rng = random.Random(seed)
    Base.metadata.create_all(engine)
    today = date.today()
    with SessionLocal() as db:
        start = db.query(Shipment).count()
        for i in range(count):
            carrier = rng.choice(list(CARRIERS))
            sla, on_time_p = CARRIERS[carrier]
            shipped = today - timedelta(days=rng.randint(0, 90))
            promised = shipped + timedelta(days=sla + rng.randint(0, 2))
            delivered = None
            if rng.random() < 0.93:
                delay = 0 if rng.random() < on_time_p else rng.randint(1, 4)
                candidate = promised - timedelta(days=rng.randint(0, 1)) + timedelta(days=delay)
                if candidate <= today:
                    delivered = max(candidate, shipped)
            origin, dest = rng.sample(CITIES, 2)
            db.add(Shipment(reference=f"SHP-{start + i + 1:06d}", carrier=carrier, origin=origin,
                            destination=dest, shipped_on=shipped, promised_on=promised, delivered_on=delivered))
        db.commit()
    print(f"inserted {count} shipments")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--count", type=int, default=500)
    p.add_argument("--seed", type=int, default=42)
    a = p.parse_args()
    main(a.count, a.seed)
