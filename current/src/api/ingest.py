from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from datetime import datetime
from typing import Optional
from core.models import MeterReading  # your SQLAlchemy model or ORM wrapper
from core.database import get_db  # however you get DB sessions

router = APIRouter(prefix="/ingest")

class MeterReadingIn(BaseModel):
    nmi: str
    timestamp: datetime
    kw: float
    kwh: Optional[float] = None
    kva: Optional[float] = None
    reading_id: Optional[str] = None

@router.post("/meter-reading")
def ingest_meter_reading(payload: MeterReadingIn):
    session = get_db()
    # Example using SQLAlchemy core or ORM
    try:
        # upsert pattern - pseudo code; adapt to your ORM
        existing = session.query(MeterReading) \
            .filter_by(nmi=payload.nmi, timestamp=payload.timestamp).first()
        if existing:
            # update if necessary
            existing.kw = payload.kw
            if payload.kwh is not None:
                existing.kwh = payload.kwh
            session.commit()
            return {"status": "updated", "timestamp": str(payload.timestamp)}
        else:
            new = MeterReading(nmi=payload.nmi, timestamp=payload.timestamp,
                               kw=payload.kw, kwh=payload.kwh, kva=payload.kva)
            session.add(new)
            session.commit()
            return {"status": "inserted", "timestamp": str(payload.timestamp)}
    except Exception as e:
        session.rollback()
        raise HTTPException(status_code=500, detail=str(e))