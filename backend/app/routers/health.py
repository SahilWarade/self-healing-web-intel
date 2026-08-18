"""
Health router — health check and heal event management.

ENDPOINTS:
  GET  /api/health            → Basic health check
  GET  /api/heal/events       → List all heal events
  POST /api/heal/trigger      → Manually trigger self-healing
"""

import logging
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from app.database import get_db
from app.models import HealEvent
from app.schemas import HealEventOut, HealTriggerRequest, HealTriggerResponse
from app.services.healer import trigger_heal
from app.config import get_settings

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])
settings = get_settings()


@router.get("/api/health")
async def health_check():
    """Basic health check — used by monitoring and Docker HEALTHCHECK."""
    return {
        "status": "healthy",
        "service": "Self-Healing Web Intelligence Agent",
        "target": settings.target_url,
        "collector_id": settings.bright_data_collector_id or "not configured",
    }


@router.get("/api/heal/events", response_model=list[HealEventOut])
async def list_heal_events(
    limit: int = 20,
    db: AsyncSession = Depends(get_db)
):
    """List all self-healing events, most recent first."""
    result = await db.execute(
        select(HealEvent).order_by(desc(HealEvent.triggered_at)).limit(limit)
    )
    events = result.scalars().all()
    return [HealEventOut.model_validate(e) for e in events]


@router.post("/api/heal/trigger", response_model=HealTriggerResponse)
async def manual_heal_trigger(
    request: HealTriggerRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Manually trigger self-healing. Useful for demo purposes —
    you can trigger healing even without an actual failure.
    """
    if not settings.bright_data_collector_id:
        raise HTTPException(
            status_code=400,
            detail="Collector ID not configured. Set BRIGHT_DATA_COLLECTOR_ID in .env"
        )

    heal_event = await trigger_heal(
        db,
        reason=request.reason,
        error_message="Manual trigger via API",
    )

    return HealTriggerResponse(
        heal_event_id=heal_event.id,
        status=heal_event.status,
        message=(
            "Self-healing completed successfully"
            if heal_event.success
            else f"Self-healing failed: {heal_event.heal_output}"
        ),
    )
