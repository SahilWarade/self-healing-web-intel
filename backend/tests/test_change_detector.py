"""
Tests for the change detection engine.

Run with:  .venv\\Scripts\\pytest tests/ -v
"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from app.services.change_detector import detect_changes
from app.schemas import ChangeReport


def make_story(story_id, rank, score, comment_count, title="Test Story"):
    """Helper: create a mock Story ORM object."""
    s = MagicMock()
    s.story_id = story_id
    s.rank = rank
    s.score = score
    s.comment_count = comment_count
    s.title = title
    s.tags = ["test"]
    return s


@pytest.mark.asyncio
async def test_detects_new_story():
    """A story in new snapshot but not old should be flagged as 'new'."""
    db = AsyncMock()

    # Old snapshot: only story A
    old_result = MagicMock()
    old_result.scalars.return_value.all.return_value = [
        make_story("story_a", rank=1, score=10, comment_count=5)
    ]

    # New snapshot: story A + new story B
    new_result = MagicMock()
    new_result.scalars.return_value.all.return_value = [
        make_story("story_a", rank=1, score=12, comment_count=5),
        make_story("story_b", rank=2, score=3, comment_count=0, title="Brand New"),
    ]

    db.execute = AsyncMock(side_effect=[old_result, new_result])

    report = await detect_changes(db, old_snapshot_id=1, new_snapshot_id=2)

    new_changes = [c for c in report.changes if c.change_type == "new"]
    assert len(new_changes) == 1
    assert new_changes[0].story_id == "story_b"
    assert new_changes[0].title == "Brand New"


@pytest.mark.asyncio
async def test_detects_removed_story():
    """A story in old snapshot but not new should be flagged as 'removed'."""
    db = AsyncMock()

    old_result = MagicMock()
    old_result.scalars.return_value.all.return_value = [
        make_story("story_a", rank=1, score=10, comment_count=5),
        make_story("story_b", rank=2, score=3, comment_count=0, title="Going Away"),
    ]

    new_result = MagicMock()
    new_result.scalars.return_value.all.return_value = [
        make_story("story_a", rank=1, score=10, comment_count=5),
    ]

    db.execute = AsyncMock(side_effect=[old_result, new_result])

    report = await detect_changes(db, old_snapshot_id=1, new_snapshot_id=2)

    removed = [c for c in report.changes if c.change_type == "removed"]
    assert len(removed) == 1
    assert removed[0].story_id == "story_b"


@pytest.mark.asyncio
async def test_detects_score_change():
    """A story whose score changes between snapshots should be flagged."""
    db = AsyncMock()

    old_result = MagicMock()
    old_result.scalars.return_value.all.return_value = [
        make_story("story_a", rank=1, score=10, comment_count=5)
    ]

    new_result = MagicMock()
    new_result.scalars.return_value.all.return_value = [
        make_story("story_a", rank=1, score=25, comment_count=5)
    ]

    db.execute = AsyncMock(side_effect=[old_result, new_result])

    report = await detect_changes(db, old_snapshot_id=1, new_snapshot_id=2)

    score_changes = [c for c in report.changes if c.change_type == "score_change"]
    assert len(score_changes) == 1
    assert score_changes[0].details["old_score"] == 10
    assert score_changes[0].details["new_score"] == 25
    assert score_changes[0].details["delta"] == 15


@pytest.mark.asyncio
async def test_detects_rank_change():
    """A story that moved position should have direction and delta."""
    db = AsyncMock()

    old_result = MagicMock()
    old_result.scalars.return_value.all.return_value = [
        make_story("story_a", rank=5, score=10, comment_count=0)
    ]

    new_result = MagicMock()
    new_result.scalars.return_value.all.return_value = [
        make_story("story_a", rank=2, score=10, comment_count=0)
    ]

    db.execute = AsyncMock(side_effect=[old_result, new_result])

    report = await detect_changes(db, old_snapshot_id=1, new_snapshot_id=2)

    rank_changes = [c for c in report.changes if c.change_type == "rank_change"]
    assert len(rank_changes) == 1
    assert rank_changes[0].details["direction"] == "up"
    assert rank_changes[0].details["delta"] == 3


@pytest.mark.asyncio
async def test_no_changes_when_identical():
    """Identical snapshots should produce zero changes."""
    db = AsyncMock()

    story = make_story("story_a", rank=1, score=10, comment_count=5)

    result1 = MagicMock()
    result1.scalars.return_value.all.return_value = [story]
    result2 = MagicMock()
    result2.scalars.return_value.all.return_value = [story]

    db.execute = AsyncMock(side_effect=[result1, result2])

    report = await detect_changes(db, old_snapshot_id=1, new_snapshot_id=2)

    assert report.changes == []
    assert report.summary_stats["total_changes"] == 0


@pytest.mark.asyncio
async def test_summary_stats_are_correct():
    """Summary stats should accurately count each change type."""
    db = AsyncMock()

    old_result = MagicMock()
    old_result.scalars.return_value.all.return_value = [
        make_story("a", rank=1, score=10, comment_count=2),
        make_story("b", rank=2, score=5,  comment_count=0),
    ]

    new_result = MagicMock()
    new_result.scalars.return_value.all.return_value = [
        make_story("a", rank=2, score=15, comment_count=2),  # rank + score change
        make_story("c", rank=1, score=1,  comment_count=0),  # new
        # b is removed
    ]

    db.execute = AsyncMock(side_effect=[old_result, new_result])

    report = await detect_changes(db, old_snapshot_id=1, new_snapshot_id=2)

    assert report.summary_stats["new_stories"] == 1
    assert report.summary_stats["removed"] == 1
    assert report.summary_stats["rank_changes"] == 1
    assert report.summary_stats["score_changes"] == 1
    assert report.summary_stats["total_changes"] == 4
