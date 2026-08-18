"""
Data router — endpoints for viewing snapshots, stories, and changes.

ENDPOINTS:
  GET  /api/data/snapshots              → List all snapshots
  GET  /api/data/snapshots/{id}         → Get snapshot with stories
  GET  /api/data/snapshots/latest       → Get most recent snapshot
  GET  /api/data/changes/{old}/{new}    → Diff two snapshots + LLM analysis
  GET  /api/data/changes/latest         → Diff the last two snapshots
"""

import logging
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from app.database import get_db
from app.models import Snapshot, Story
from app.schemas import SnapshotOut, SnapshotDetailOut, StoryOut, ChangeReport
from app.services.change_detector import detect_changes
from app.services.llm_analyzer import analyze_changes

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/data", tags=["data"])


@router.get("/snapshots", response_model=list[SnapshotOut])
async def list_snapshots(
    limit: int = 20,
    db: AsyncSession = Depends(get_db)
):
    """List all snapshots, most recent first."""
    result = await db.execute(
        select(Snapshot).order_by(desc(Snapshot.collected_at)).limit(limit)
    )
    snapshots = result.scalars().all()
    return [SnapshotOut.model_validate(s) for s in snapshots]


@router.get("/snapshots/latest", response_model=SnapshotDetailOut)
async def get_latest_snapshot(db: AsyncSession = Depends(get_db)):
    """Get the most recent completed snapshot with its stories."""
    result = await db.execute(
        select(Snapshot)
        .where(Snapshot.status == "completed")
        .order_by(desc(Snapshot.collected_at))
        .limit(1)
    )
    snapshot = result.scalar_one_or_none()

    if not snapshot:
        raise HTTPException(status_code=404, detail="No completed snapshots found")

    # Load stories
    stories_result = await db.execute(
        select(Story)
        .where(Story.snapshot_id == snapshot.id)
        .order_by(Story.rank)
    )
    stories = stories_result.scalars().all()

    return SnapshotDetailOut(
        id=snapshot.id,
        bright_data_snapshot_id=snapshot.bright_data_snapshot_id,
        collected_at=snapshot.collected_at,
        status=snapshot.status,
        story_count=snapshot.story_count,
        error_message=snapshot.error_message,
        stories=[StoryOut.model_validate(s) for s in stories],
    )


@router.get("/snapshots/{snapshot_id}", response_model=SnapshotDetailOut)
async def get_snapshot(snapshot_id: int, db: AsyncSession = Depends(get_db)):
    """Get a specific snapshot with its stories."""
    result = await db.execute(
        select(Snapshot).where(Snapshot.id == snapshot_id)
    )
    snapshot = result.scalar_one_or_none()

    if not snapshot:
        raise HTTPException(status_code=404, detail=f"Snapshot {snapshot_id} not found")

    stories_result = await db.execute(
        select(Story)
        .where(Story.snapshot_id == snapshot.id)
        .order_by(Story.rank)
    )
    stories = stories_result.scalars().all()

    return SnapshotDetailOut(
        id=snapshot.id,
        bright_data_snapshot_id=snapshot.bright_data_snapshot_id,
        collected_at=snapshot.collected_at,
        status=snapshot.status,
        story_count=snapshot.story_count,
        error_message=snapshot.error_message,
        stories=[StoryOut.model_validate(s) for s in stories],
    )


@router.get("/changes/latest", response_model=ChangeReport)
async def get_latest_changes(
    include_llm: bool = True,
    db: AsyncSession = Depends(get_db)
):
    """
    Compare the two most recent completed snapshots and return changes.
    Optionally includes LLM analysis.
    """
    result = await db.execute(
        select(Snapshot)
        .where(Snapshot.status == "completed")
        .order_by(desc(Snapshot.collected_at))
        .limit(2)
    )
    snapshots = result.scalars().all()

    if len(snapshots) < 2:
        raise HTTPException(
            status_code=404,
            detail="Need at least 2 completed snapshots to compare"
        )

    new_snapshot, old_snapshot = snapshots[0], snapshots[1]

    report = await detect_changes(db, old_snapshot.id, new_snapshot.id)

    if include_llm and report.changes:
        report.llm_analysis = await analyze_changes(report)

    return report


@router.get("/changes/{old_id}/{new_id}", response_model=ChangeReport)
async def get_changes(
    old_id: int,
    new_id: int,
    include_llm: bool = True,
    db: AsyncSession = Depends(get_db)
):
    """Compare two specific snapshots and return changes with LLM analysis."""
    # Verify both snapshots exist
    for sid in [old_id, new_id]:
        result = await db.execute(select(Snapshot).where(Snapshot.id == sid))
        if not result.scalar_one_or_none():
            raise HTTPException(status_code=404, detail=f"Snapshot {sid} not found")

    report = await detect_changes(db, old_id, new_id)

    if include_llm and report.changes:
        report.llm_analysis = await analyze_changes(report)

    return report
