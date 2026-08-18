"""
Change detection engine — compares two snapshots and finds differences.

HOW IT WORKS:
1. Load stories from two snapshots (old and new)
2. Match stories by story_id (the stable lobste.rs identifier)
3. Detect four types of changes:
   - NEW: story appeared on front page (wasn't in old snapshot)
   - REMOVED: story disappeared from front page
   - RANK_CHANGE: story moved up or down in position
   - SCORE_CHANGE: story's upvote count changed
   - COMMENT_CHANGE: story's comment count changed

WHY this approach: Simple and deterministic. No ML needed — just compare
two sets of structured data and report differences. The LLM adds the
"intelligence" layer on top.
"""

import logging
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models import Story, Snapshot
from app.schemas import StoryChange, ChangeReport

logger = logging.getLogger(__name__)


async def detect_changes(
    db: AsyncSession,
    old_snapshot_id: int,
    new_snapshot_id: int
) -> ChangeReport:
    """
    Compare two snapshots and return a structured change report.
    """
    # Fetch stories from both snapshots
    old_result = await db.execute(
        select(Story).where(Story.snapshot_id == old_snapshot_id)
    )
    new_result = await db.execute(
        select(Story).where(Story.snapshot_id == new_snapshot_id)
    )

    old_stories = {s.story_id: s for s in old_result.scalars().all()}
    new_stories = {s.story_id: s for s in new_result.scalars().all()}

    changes: list[StoryChange] = []
    stats = {"new_stories": 0, "removed": 0, "rank_changes": 0,
             "score_changes": 0, "comment_changes": 0, "total_changes": 0}

    # Find NEW stories (in new but not in old)
    for sid, story in new_stories.items():
        if sid not in old_stories:
            changes.append(StoryChange(
                story_id=sid,
                title=story.title,
                change_type="new",
                details={
                    "rank": story.rank,
                    "score": story.score,
                    "tags": story.tags or [],
                }
            ))
            stats["new_stories"] += 1

    # Find REMOVED stories (in old but not in new)
    for sid, story in old_stories.items():
        if sid not in new_stories:
            changes.append(StoryChange(
                story_id=sid,
                title=story.title,
                change_type="removed",
                details={
                    "last_rank": story.rank,
                    "last_score": story.score,
                }
            ))
            stats["removed"] += 1

    # Find CHANGES in stories that appear in both snapshots
    common_ids = set(old_stories.keys()) & set(new_stories.keys())
    for sid in common_ids:
        old = old_stories[sid]
        new = new_stories[sid]

        # Rank change
        if old.rank != new.rank:
            delta = old.rank - new.rank  # positive = moved up
            changes.append(StoryChange(
                story_id=sid,
                title=new.title,
                change_type="rank_change",
                details={
                    "old_rank": old.rank,
                    "new_rank": new.rank,
                    "delta": delta,
                    "direction": "up" if delta > 0 else "down",
                }
            ))
            stats["rank_changes"] += 1

        # Score change
        if old.score != new.score:
            delta = new.score - old.score
            changes.append(StoryChange(
                story_id=sid,
                title=new.title,
                change_type="score_change",
                details={
                    "old_score": old.score,
                    "new_score": new.score,
                    "delta": delta,
                }
            ))
            stats["score_changes"] += 1

        # Comment count change
        if old.comment_count != new.comment_count:
            delta = new.comment_count - old.comment_count
            changes.append(StoryChange(
                story_id=sid,
                title=new.title,
                change_type="comment_change",
                details={
                    "old_count": old.comment_count,
                    "new_count": new.comment_count,
                    "delta": delta,
                }
            ))
            stats["comment_changes"] += 1

    stats["total_changes"] = len(changes)

    logger.info(
        f"Change detection: {stats['total_changes']} changes found "
        f"(+{stats['new_stories']} new, -{stats['removed']} removed, "
        f"↕{stats['rank_changes']} rank, Δ{stats['score_changes']} score)"
    )

    return ChangeReport(
        snapshot_old_id=old_snapshot_id,
        snapshot_new_id=new_snapshot_id,
        changes=changes,
        summary_stats=stats,
    )
