from datetime import date

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ShipmentIn(BaseModel):
    reference: str = Field(min_length=1, max_length=40, examples=["SHP-1001"])
    carrier: str = Field(min_length=1, max_length=60, examples=["Purolator"])
    origin: str = Field(min_length=1, max_length=60, examples=["Toronto, ON"])
    destination: str = Field(min_length=1, max_length=60, examples=["Waterloo, ON"])
    shipped_on: date
    promised_on: date
    delivered_on: date | None = None

    @model_validator(mode="after")
    def dates_in_order(self) -> "ShipmentIn":
        if self.promised_on < self.shipped_on:
            raise ValueError("promised_on cannot be before shipped_on")
        if self.delivered_on and self.delivered_on < self.shipped_on:
            raise ValueError("delivered_on cannot be before shipped_on")
        return self


class ShipmentOut(ShipmentIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    status: str


class DeliverIn(BaseModel):
    delivered_on: date


class Page(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[ShipmentOut]


class RowError(BaseModel):
    line: int
    error: str


class BulkResult(BaseModel):
    inserted: int
    errors: list[RowError]


class CarrierKpi(BaseModel):
    carrier: str
    shipments: int
    delivered: int
    on_time_rate: float | None = Field(description="Share of delivered shipments that arrived on or before the promised date")
    avg_transit_days: float | None
    late_open: int = Field(description="Undelivered shipments already past their promised date")


class KpiReport(BaseModel):
    as_of: date
    overall: CarrierKpi
    by_carrier: list[CarrierKpi]
