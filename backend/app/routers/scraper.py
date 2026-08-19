"""
Scraper router — endpoints to trigger and manage scrape runs.

ENDPOINTS:
  POST /api/scraper/trigger  → Start a new collection
  GET  /api/scraper/status/{snapshot_id} → Check collection status
  POST /api/scraper/collect  → Full pipeline: trigger → poll → store
"""

import logging
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.database import get_db
from app.models import Snapshot, Story
from app.schemas import TriggerResponse, SnapshotOut
from app.services.bright_data import BrightDataService, BrightDataError
from app.services.healer import trigger_heal
from app.config import get_settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/scraper", tags=["scraper"])
settings = get_settings()


@router.post("/trigger", response_model=TriggerResponse)
async def trigger_scrape(db: AsyncSession = Depends(get_db)):
    """
    Trigger a new collection run via Bright Data.
    Creates a Snapshot record and returns immediately.
    """
    bd = BrightDataService()

    # Create a new snapshot record
    snapshot = Snapshot(status="pending")
    db.add(snapshot)
    await db.commit()
    await db.refresh(snapshot)

    try:
        bd_snapshot_id = await bd.trigger_collection()
        snapshot.bright_data_snapshot_id = bd_snapshot_id
        snapshot.status = "running"
        await db.commit()

        return TriggerResponse(
            snapshot_id=snapshot.id,
            status="running",
            message=f"Collection triggered. Bright Data snapshot: {bd_snapshot_id}",
            bright_data_snapshot_id=bd_snapshot_id,
        )

    except BrightDataError as e:
        snapshot.status = "failed"
        snapshot.error_message = str(e)
        await db.commit()
        raise HTTPException(status_code=502, detail=str(e))


@router.post("/collect", response_model=SnapshotOut)
async def collect_and_store(db: AsyncSession = Depends(get_db)):
    """
    Full pipeline: trigger collection → poll until ready → store in DB.

    This is the main endpoint for scheduled runs (GitHub Actions calls this).
    It blocks until data is collected or times out.
    """
    bd = BrightDataService()

    # Create snapshot
    snapshot = Snapshot(status="pending")
    db.add(snapshot)
    await db.commit()
    await db.refresh(snapshot)

    try:
        # Trigger and wait for results
        bd_snapshot_id = await bd.trigger_collection()
        snapshot.bright_data_snapshot_id = bd_snapshot_id
        snapshot.status = "running"
        await db.commit()

        results = await bd.poll_until_ready(bd_snapshot_id)

        # Validate results — if invalid, attempt self-healing
        is_valid, error_msg = bd.validate_results(results)
        if not is_valid:
            logger.warning(f"Invalid results: {error_msg}. Triggering self-healing...")

            # Attempt self-healing
            heal_event = await trigger_heal(
                db, reason=error_msg, error_message=error_msg
            )

            if heal_event.success:
                # Retry collection after healing
                logger.info("Self-healing succeeded. Retrying collection...")
                bd_snapshot_id = await bd.trigger_collection()
                results = await bd.poll_until_ready(bd_snapshot_id)
                snapshot.bright_data_snapshot_id = bd_snapshot_id

                is_valid, error_msg = bd.validate_results(results)
                if not is_valid:
                    raise BrightDataError(f"Still invalid after healing: {error_msg}")
            else:
                raise BrightDataError(f"Self-healing failed. Original error: {error_msg}")

        # Store stories in database
        for idx, record in enumerate(results):
            # Clean the data — the scraper returns some quirky formats:
            # - rank is always 1 → use array position instead
            # - author may contain multiple space-separated usernames → take first
            # - tags may be a list or a comma-separated string
            raw_author = record.get("author", "") or ""
            clean_author = raw_author.split()[0] if raw_author else ""

            raw_tags = record.get("tags", [])
            if isinstance(raw_tags, str):
                clean_tags = [t.strip() for t in raw_tags.split(",") if t.strip()]
            else:
                clean_tags = raw_tags if isinstance(raw_tags, list) else []

            story = Story(
                snapshot_id=snapshot.id,
                story_id=record.get("story_id", f"unknown_{idx}"),
                rank=idx + 1,  # Position-based rank (scraper returns 1 for all)
                title=record.get("title", "Untitled"),
                url=record.get("url"),
                domain=record.get("domain"),
                score=record.get("score", 0),
                author=clean_author,
                tags=clean_tags,
                comment_count=record.get("comment_count", 0),
                submitted_at=record.get("submitted_at"),
            )
            db.add(story)

        snapshot.status = "completed"
        snapshot.story_count = len(results)
        snapshot.collected_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(snapshot)

        logger.info(f"Snapshot #{snapshot.id}: stored {len(results)} stories")
        return SnapshotOut.model_validate(snapshot)

    except BrightDataError as e:
        snapshot.status = "failed"
        snapshot.error_message = str(e)
        await db.commit()
        raise HTTPException(status_code=502, detail=str(e))

    except Exception as e:
        snapshot.status = "failed"
        snapshot.error_message = str(e)
        await db.commit()
        raise HTTPException(status_code=500, detail=str(e))
