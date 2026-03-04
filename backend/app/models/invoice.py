import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import Date, Index, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Invoice(Base):
    __tablename__ = "invoices"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    invoice_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    external_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=datetime.utcnow, onupdate=datetime.utcnow)

    # Electricity
    client_name: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    client_number: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    total_amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2), nullable=True)
    total_consumption_kwh: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2), nullable=True)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)

    # Gas
    total_consumption_mwh: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 3), nullable=True)
    currency: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    billing_period: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    billing_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # Leasing
    contract_number: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    contract_or_asset_description: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    amount: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2), nullable=True)
    lease_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    raw_metadata: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)

    __table_args__ = (
        Index("ix_invoices_type_due", "invoice_type", "due_date"),
    )
