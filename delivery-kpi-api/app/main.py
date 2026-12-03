"""Delivery KPI API.

A small REST service that stores shipments and reports on-time delivery KPIs
by carrier. Run with ``uvicorn app.main:app --reload`` and open /docs.
"""

import csv
import io
from contextlib import asynccontextmanager
from datetime import date

from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile, status
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import kpis
from .db import Base, engine, get_session
from .models import Shipment
from .schemas import BulkResult, DeliverIn, KpiReport, Page, RowError, ShipmentIn, ShipmentOut

MAX_UPLOAD_BYTES = 5 * 1024 * 1024


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(
    title="Delivery KPI API",
    version="0.1.0",
    description="Track shipments and report on-time delivery performance by carrier.",
    lifespan=lifespan,
)


def to_out(s: Shipment, today: date | None = None) -> ShipmentOut:
    return ShipmentOut(
        id=s.id,
        reference=s.reference,
        carrier=s.carrier,
        origin=s.origin,
        destination=s.destination,
        shipped_on=s.shipped_on,
        promised_on=s.promised_on,
        delivered_on=s.delivered_on,
        status=kpis.status_of(s, today or date.today()),
    )


@app.get("/health", tags=["meta"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/shipments", response_model=ShipmentOut, status_code=status.HTTP_201_CREATED, tags=["shipments"])
def create_shipment(body: ShipmentIn, db: Session = Depends(get_session)) -> ShipmentOut:
    shipment = Shipment(**body.model_dump())
    db.add(shipment)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, f"reference '{body.reference}' already exists")
    return to_out(shipment)


@app.post("/shipments/bulk", response_model=BulkResult, tags=["shipments"])
async def bulk_upload(file: UploadFile = File(...), db: Session = Depends(get_session)) -> BulkResult:
    """Load shipments from a CSV with a header row matching the ShipmentIn fields.

    Valid rows are inserted; invalid rows are skipped and reported by file line
    number so the sender can fix and resend just those rows.
    """
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "file larger than 5 MB")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "file must be UTF-8 CSV")

    existing = set(db.scalars(select(Shipment.reference)))
    errors: list[RowError] = []
    to_insert: list[Shipment] = []
    for line, row in enumerate(csv.DictReader(io.StringIO(text)), start=2):
        clean = {k.strip(): (v.strip() if v else None) for k, v in row.items() if k}
        if not clean.get("delivered_on"):
            clean["delivered_on"] = None
        try:
            item = ShipmentIn(**clean)
        except ValidationError as exc:
            first = exc.errors()[0]
            field = ".".join(str(p) for p in first["loc"]) or "row"
            errors.append(RowError(line=line, error=f"{field}: {first['msg']}"))
            continue
        if item.reference in existing:
            errors.append(RowError(line=line, error=f"reference '{item.reference}' already exists"))
            continue
        existing.add(item.reference)
        to_insert.append(Shipment(**item.model_dump()))

    db.add_all(to_insert)
    db.commit()
    return BulkResult(inserted=len(to_insert), errors=errors)


@app.get("/shipments", response_model=Page, tags=["shipments"])
def list_shipments(
    carrier: str | None = None,
    shipped_from: date | None = None,
    shipped_to: date | None = None,
    delivered: bool | None = Query(None, description="true = delivered only, false = open only"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_session),
) -> Page:
    q = select(Shipment)
    if carrier:
        q = q.where(Shipment.carrier == carrier)
    if shipped_from:
        q = q.where(Shipment.shipped_on >= shipped_from)
    if shipped_to:
        q = q.where(Shipment.shipped_on <= shipped_to)
    if delivered is not None:
        q = q.where(Shipment.delivered_on.is_not(None) if delivered else Shipment.delivered_on.is_(None))
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = db.scalars(q.order_by(Shipment.shipped_on.desc(), Shipment.id.desc()).limit(limit).offset(offset))
    return Page(total=total, limit=limit, offset=offset, items=[to_out(s) for s in rows])


@app.get("/shipments/{shipment_id}", response_model=ShipmentOut, tags=["shipments"])
def get_shipment(shipment_id: int, db: Session = Depends(get_session)) -> ShipmentOut:
    s = db.get(Shipment, shipment_id)
    if not s:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "shipment not found")
    return to_out(s)


@app.patch("/shipments/{shipment_id}/deliver", response_model=ShipmentOut, tags=["shipments"])
def mark_delivered(shipment_id: int, body: DeliverIn, db: Session = Depends(get_session)) -> ShipmentOut:
    s = db.get(Shipment, shipment_id)
    if not s:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "shipment not found")
    if body.delivered_on < s.shipped_on:
        raise HTTPException(422, "delivered_on cannot be before shipped_on")
    s.delivered_on = body.delivered_on
    db.commit()
    return to_out(s)


@app.get("/kpis", response_model=KpiReport, tags=["kpis"])
def get_kpis(
    shipped_from: date | None = None,
    shipped_to: date | None = None,
    as_of: date | None = Query(None, description="Date used to decide whether open shipments are late. Defaults to today."),
    db: Session = Depends(get_session),
) -> KpiReport:
    today = as_of or date.today()
    q = select(Shipment)
    if shipped_from:
        q = q.where(Shipment.shipped_on >= shipped_from)
    if shipped_to:
        q = q.where(Shipment.shipped_on <= shipped_to)
    overall, rows = kpis.by_carrier(db.scalars(q), today)
    return KpiReport(as_of=today, overall=overall, by_carrier=rows)
