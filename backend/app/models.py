"""
SQLAlchemy ORM models — the database schema.

THREE TABLES:
- Story: A single story from lobste.rs at a point in time
- Snapshot: Groups stories from a single scrape run (like a "version")
- HealEvent: Logs every self-healing attempt for the dashboard

WHY separate Story and Snapshot: This lets us compare any two snapshots to find
what changed. Each snapshot is a frozen picture of the front page at that moment.
"""

from datetime import datetime, timezone
from sqlalchemy import (
    Column, Integer, String, Float, DateTime, Text, ForeignKey, JSON, Boolean
)
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    """Base class for all ORM models."""
    pass


class Snapshot(Base):
    """
    A single scrape run. Each time we collect data, we create one Snapshot
    containing many Stories. This lets us diff any two snapshots.
    """
    __tablename__ = "snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    # Bright Data snapshot ID returned by the API (s_xxxxx)
    bright_data_snapshot_id = Column(String, nullable=True)
    collected_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    status = Column(String, default="pending")  # pending, running, completed, failed
    story_count = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)

    # One snapshot contains many stories
    stories = relationship("Story", back_populates="snapshot", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Snapshot #{self.id} at {self.collected_at} ({self.status})>"


class Story(Base):
    """
    A single story from the lobste.rs front page, captured during a snapshot.
    Fields match what we extract from the HTML via Bright Data.
    """
    __tablename__ = "stories"

    id = Column(Integer, primary_key=True, autoincrement=True)
    snapshot_id = Column(Integer, ForeignKey("snapshots.id"), nullable=False)

    # Story identity (stable across snapshots)
    story_id = Column(String, nullable=False)      # lobste.rs short ID e.g. "ykq7ym"

    # Story data (some fields change over time)
    rank = Column(Integer)                          # Position on front page (changes!)
    title = Column(String, nullable=False)
    url = Column(String)                            # External link URL
    domain = Column(String)                         # e.g. "acadia.engineering"
    score = Column(Integer, default=0)              # Upvotes (changes!)
    author = Column(String)
    tags = Column(JSON, default=list)               # e.g. ["databases", "elm"]
    comment_count = Column(Integer, default=0)      # Changes!
    submitted_at = Column(String, nullable=True)    # Original submission time

    snapshot = relationship("Snapshot", back_populates="stories")

    def __repr__(self):
        return f"<Story '{self.title[:30]}...' rank={self.rank} score={self.score}>"

    def to_dict(self):
        """Convert to dict for JSON serialization and comparison."""
        return {
            "story_id": self.story_id,
            "rank": self.rank,
            "title": self.title,
            "url": self.url,
            "domain": self.domain,
            "score": self.score,
            "author": self.author,
            "tags": self.tags,
            "comment_count": self.comment_count,
            "submitted_at": self.submitted_at,
        }


class HealEvent(Base):
    """
    Logs each self-healing attempt. Tracks whether the heal succeeded,
    what the error was, and how long it took.
    """
    __tablename__ = "heal_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    triggered_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    completed_at = Column(DateTime, nullable=True)
    collector_id = Column(String, nullable=False)
    trigger_reason = Column(Text)            # Why we triggered healing
    status = Column(String, default="pending")  # pending, healing, success, failed
    error_before = Column(Text, nullable=True)   # The error that triggered healing
    heal_output = Column(Text, nullable=True)    # stdout from bdata scraper heal
    success = Column(Boolean, default=False)

    def __repr__(self):
        return f"<HealEvent #{self.id} {self.status}>"
