"""
Self-healing service — orchestrates scraper repair when it breaks.

FLOW:
1. Scraper produces broken/empty results
2. BrightDataService.validate_results() returns (False, error_message)
3. This module calls `bdata scraper heal` via subprocess
4. If healing succeeds, the same Collector ID still works
5. Downstream pipeline (FastAPI → DB → change detection) continues unchanged

WHY subprocess: The `bdata` CLI is a Node.js tool. We shell out to it from
Python. This is intentional — it demonstrates the hackathon requirement that
self-healing uses the actual `bdata scraper heal` command.
"""

import logging
import asyncio
import subprocess
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import get_settings
from app.models import HealEvent

logger = logging.getLogger(__name__)
settings = get_settings()


async def trigger_heal(
    db: AsyncSession,
    reason: str,
    error_message: str = "",
) -> HealEvent:
    """
    Trigger self-healing for the configured collector.

    Steps:
    1. Log the heal event in the database
    2. Run `bdata scraper heal` as a subprocess
    3. Auto-approve the fix with `bdata scraper approve`
    4. Update the heal event with results

    Returns the HealEvent record.
    """
    collector_id = settings.bright_data_collector_id

    # Create heal event record
    heal_event = HealEvent(
        collector_id=collector_id,
        trigger_reason=reason,
        error_before=error_message,
        status="healing",
    )
    db.add(heal_event)
    await db.commit()
    await db.refresh(heal_event)

    logger.info(f"Self-healing triggered for collector {collector_id}: {reason}")

    try:
        # Step 1: Run bdata scraper heal
        heal_output = await _run_bdata_heal(collector_id, reason)

        # Step 2: Auto-approve the fix
        approve_output = await _run_bdata_approve(collector_id)

        # Update heal event
        heal_event.status = "success"
        heal_event.success = True
        heal_event.heal_output = f"HEAL:\n{heal_output}\n\nAPPROVE:\n{approve_output}"
        heal_event.completed_at = datetime.now(timezone.utc)

        logger.info(f"Self-healing succeeded for collector {collector_id}")

    except Exception as e:
        heal_event.status = "failed"
        heal_event.success = False
        heal_event.heal_output = str(e)
        heal_event.completed_at = datetime.now(timezone.utc)

        logger.error(f"Self-healing failed: {e}")

    await db.commit()
    await db.refresh(heal_event)
    return heal_event


async def _run_bdata_heal(collector_id: str, reason: str) -> str:
    """
    Run `bdata scraper heal` as a subprocess.

    Uses --auto-approve flag for automated pipeline (no human approval gate).
    """
    cmd = [
        "bdata", "scraper", "heal",
        collector_id,
        reason,
        "--url", settings.target_url,
    ]

    logger.info(f"Running: {' '.join(cmd)}")

    # Run in a thread pool to avoid blocking the event loop
    result = await asyncio.to_thread(
        subprocess.run,
        cmd,
        capture_output=True,
        text=True,
        timeout=120,  # 2 minute timeout for healing
    )

    if result.returncode != 0:
        error = result.stderr or result.stdout or "Unknown error"
        raise RuntimeError(f"bdata scraper heal failed (exit {result.returncode}): {error}")

    return result.stdout


async def _run_bdata_approve(collector_id: str) -> str:
    """Run `bdata scraper approve` to accept the healing fix."""
    cmd = ["bdata", "scraper", "approve", collector_id]

    logger.info(f"Running: {' '.join(cmd)}")

    result = await asyncio.to_thread(
        subprocess.run,
        cmd,
        capture_output=True,
        text=True,
        timeout=60,
    )

    if result.returncode != 0:
        error = result.stderr or result.stdout or "Unknown error"
        raise RuntimeError(f"bdata scraper approve failed (exit {result.returncode}): {error}")

    return result.stdout
