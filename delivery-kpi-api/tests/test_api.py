from datetime import date

from app.kpis import status_of
from app.models import Shipment


def ship(ref, carrier="Purolator", shipped="2026-11-01", promised="2026-11-04", delivered=None):
    return {
        "reference": ref,
        "carrier": carrier,
        "origin": "Toronto, ON",
        "destination": "Waterloo, ON",
        "shipped_on": shipped,
        "promised_on": promised,
        "delivered_on": delivered,
    }


def test_create_and_get(client):
    r = client.post("/shipments", json=ship("S1"))
    assert r.status_code == 201
    sid = r.json()["id"]
    assert client.get(f"/shipments/{sid}").json()["reference"] == "S1"
    assert client.get("/shipments/999").status_code == 404


def test_duplicate_reference_conflict(client):
    client.post("/shipments", json=ship("S1"))
    assert client.post("/shipments", json=ship("S1")).status_code == 409


def test_date_validation(client):
    r = client.post("/shipments", json=ship("S1", shipped="2026-11-05", promised="2026-11-01"))
    assert r.status_code == 422


def test_deliver_and_filters(client):
    a = client.post("/shipments", json=ship("A", carrier="UPS")).json()["id"]
    client.post("/shipments", json=ship("B", carrier="Canpar"))
    assert client.patch(f"/shipments/{a}/deliver", json={"delivered_on": "2026-10-01"}).status_code == 422
    assert client.patch(f"/shipments/{a}/deliver", json={"delivered_on": "2026-11-03"}).json()["status"] == "delivered_on_time"

    page = client.get("/shipments", params={"carrier": "UPS"}).json()
    assert page["total"] == 1
    assert client.get("/shipments", params={"delivered": False}).json()["items"][0]["reference"] == "B"
    assert client.get("/shipments", params={"limit": 1, "offset": 1}).json()["total"] == 2


def test_kpis(client):
    client.post("/shipments", json=ship("1", carrier="UPS", delivered="2026-11-03"))  # on time, 2 days
    client.post("/shipments", json=ship("2", carrier="UPS", delivered="2026-11-06"))  # late, 5 days
    client.post("/shipments", json=ship("3", carrier="UPS"))  # open, past promise -> late_open
    client.post("/shipments", json=ship("4", carrier="Canpar", promised="2026-12-30"))  # open, not late

    r = client.get("/kpis", params={"as_of": "2026-11-10"}).json()
    ups = next(k for k in r["by_carrier"] if k["carrier"] == "UPS")
    assert ups == {
        "carrier": "UPS",
        "shipments": 3,
        "delivered": 2,
        "on_time_rate": 0.5,
        "avg_transit_days": 3.5,
        "late_open": 1,
    }
    canpar = next(k for k in r["by_carrier"] if k["carrier"] == "Canpar")
    assert canpar["on_time_rate"] is None
    assert r["overall"]["shipments"] == 4


def test_bulk_upload_reports_bad_lines(client):
    client.post("/shipments", json=ship("DUP"))
    csv = (
        "reference,carrier,origin,destination,shipped_on,promised_on,delivered_on\n"
        "B1,UPS,Toronto,Waterloo,2026-11-01,2026-11-03,2026-11-02\n"
        "B2,UPS,Toronto,Waterloo,not-a-date,2026-11-03,\n"
        "DUP,UPS,Toronto,Waterloo,2026-11-01,2026-11-03,\n"
        "B4,UPS,Toronto,Waterloo,2026-11-01,2026-11-03,\n"
        "B4,UPS,Toronto,Waterloo,2026-11-01,2026-11-03,\n"
    )
    r = client.post("/shipments/bulk", files={"file": ("s.csv", csv, "text/csv")}).json()
    assert r["inserted"] == 2
    assert [e["line"] for e in r["errors"]] == [3, 4, 6]


def test_status_of():
    s = Shipment(shipped_on=date(2026, 1, 1), promised_on=date(2026, 1, 3), delivered_on=None)
    assert status_of(s, date(2026, 1, 2)) == "in_transit"
    assert status_of(s, date(2026, 1, 4)) == "late"
