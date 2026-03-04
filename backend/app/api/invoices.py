from datetime import date
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.models import Invoice
from app.schemas import InvoiceListResponse, InvoiceResponse

router = APIRouter(prefix="/invoices", tags=["invoices"])


@router.get("", response_model=InvoiceListResponse)
async def list_invoices(
    db: AsyncSession = Depends(get_db),
    type: Optional[str] = Query(None, description="electricity | leasing"),
    from_date: Optional[date] = Query(None, alias="from"),
    to_date: Optional[date] = Query(None, alias="to"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
) -> InvoiceListResponse:
    q = select(Invoice)
    count_q = select(func.count()).select_from(Invoice)
    if type:
        q = q.where(Invoice.invoice_type == type)
        count_q = count_q.where(Invoice.invoice_type == type)
    if from_date:
        q = q.where(Invoice.due_date >= from_date)
        count_q = count_q.where(Invoice.due_date >= from_date)
    if to_date:
        q = q.where(Invoice.due_date <= to_date)
        count_q = count_q.where(Invoice.due_date <= to_date)
    q = q.order_by(Invoice.due_date.desc().nullslast(), Invoice.created_at.desc()).offset(skip).limit(limit)
    total = (await db.execute(count_q)).scalar() or 0
    result = await db.execute(q)
    rows = result.scalars().all()
    return InvoiceListResponse(
        items=[InvoiceResponse.model_validate(r) for r in rows],
        total=total,
    )


@router.get("/{invoice_id}", response_model=InvoiceResponse)
async def get_invoice(
    invoice_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> InvoiceResponse:
    result = await db.execute(select(Invoice).where(Invoice.id == invoice_id))
    inv = result.scalar_one_or_none()
    if inv is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Invoice not found")
    return InvoiceResponse.model_validate(inv)
