from datetime import date

from sqlalchemy import Date, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class Shipment(Base):
    __tablename__ = "shipments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reference: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    carrier: Mapped[str] = mapped_column(String(60), index=True)
    origin: Mapped[str] = mapped_column(String(60))
    destination: Mapped[str] = mapped_column(String(60))
    shipped_on: Mapped[date] = mapped_column(Date, index=True)
    promised_on: Mapped[date] = mapped_column(Date)
    delivered_on: Mapped[date | None] = mapped_column(Date, nullable=True)

    __table_args__ = (Index("ix_shipments_carrier_shipped", "carrier", "shipped_on"),)
