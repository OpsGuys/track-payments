from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class InvoiceBase(BaseModel):
    invoice_type: str
    source: str
    external_id: Optional[str] = None
    due_date: Optional[date] = None
    client_name: Optional[str] = None
    address: Optional[str] = None
    client_number: Optional[str] = None
    total_amount: Optional[Decimal] = None
    total_consumption_kwh: Optional[Decimal] = None
    total_consumption_mwh: Optional[Decimal] = None
    currency: Optional[str] = None
    billing_period: Optional[str] = None
    billing_date: Optional[date] = None
    contract_number: Optional[str] = None
    contract_or_asset_description: Optional[str] = None
    amount: Optional[Decimal] = None
    lease_type: Optional[str] = None
    raw_metadata: Optional[dict] = None


class InvoiceCreate(InvoiceBase):
    pass


class InvoiceResponse(InvoiceBase):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    created_at: datetime
    updated_at: datetime


class InvoiceListResponse(BaseModel):
    items: list[InvoiceResponse]
    total: int
