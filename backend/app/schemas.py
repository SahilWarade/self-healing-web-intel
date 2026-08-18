"""
Pydantic schemas — request/response validation and serialization.

WHY separate from models: SQLAlchemy models define the database structure.
Pydantic schemas define the API contract. Keeping them separate means we can
change one without affecting the other.
"""

from pydantic import BaseModel
from datetime import datetime
from typing import Optional


# --- Story schemas ---

class StoryOut(BaseModel):
    """A single story as returned by the API."""
    story_id: str
    rank: Optional[int] = None
    title: str
    url: Optional[str] = None
    domain: Optional[str] = None
    score: int = 0
    author: Optional[str] = None
    tags: list[str] = []
    comment_count: int = 0
    submitted_at: Optional[str] = None

    model_config = {"from_attributes": True}


# --- Snapshot schemas ---

class SnapshotOut(BaseModel):
    """A snapshot (scrape run) as returned by the API."""
    id: int
    bright_data_snapshot_id: Optional[str] = None
    collected_at: datetime
    status: str
    story_count: int
    error_message: Optional[str] = None

    model_config = {"from_attributes": True}


class SnapshotDetailOut(SnapshotOut):
    """Snapshot with all its stories included."""
    stories: list[StoryOut] = []


# --- Change detection schemas ---

class StoryChange(BaseModel):
    """Describes what changed for a single story between two snapshots."""
    story_id: str
    title: str
    change_type: str  # "rank_change", "score_change", "new", "removed", "comment_change"
    details: dict  # e.g. {"old_rank": 3, "new_rank": 1, "delta": -2}


class ChangeReport(BaseModel):
    """Full change report between two snapshots."""
    snapshot_old_id: int
    snapshot_new_id: int
    changes: list[StoryChange]
    summary_stats: dict  # e.g. {"new_stories": 3, "removed": 2, "rank_changes": 5}
    llm_analysis: Optional[str] = None  # Gemini's explanation


# --- Heal event schemas ---

class HealEventOut(BaseModel):
    """A self-healing event as returned by the API."""
    id: int
    triggered_at: datetime
    completed_at: Optional[datetime] = None
    collector_id: str
    trigger_reason: Optional[str] = None
    status: str
    error_before: Optional[str] = None
    heal_output: Optional[str] = None
    success: bool

    model_config = {"from_attributes": True}


# --- Trigger schemas ---

class TriggerResponse(BaseModel):
    """Response when triggering a scrape."""
    snapshot_id: int
    status: str
    message: str
    bright_data_snapshot_id: Optional[str] = None


class HealTriggerRequest(BaseModel):
    """Request to trigger self-healing."""
    reason: str = "Scraper output validation failed"


class HealTriggerResponse(BaseModel):
    """Response when triggering self-healing."""
    heal_event_id: int
    status: str
    message: str
