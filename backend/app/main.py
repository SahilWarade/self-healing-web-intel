"""
FastAPI application entrypoint.

This is where everything comes together:
- Database initialization on startup
- Router registration
- CORS middleware for the React frontend
- Logging configuration
"""

import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import init_db
from app.routers import scraper, data, health

settings = get_settings()

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper()),
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Startup/shutdown lifecycle.
    - On startup: create database tables (dev convenience)
    - On shutdown: nothing needed (connections auto-close)
    """
    logger.info("Starting Self-Healing Web Intelligence Agent")
    logger.info(f"Target: {settings.target_url}")
    logger.info(f"Collector: {settings.bright_data_collector_id or 'not configured'}")
    logger.info(f"Environment: {settings.app_env}")

    await init_db()
    logger.info("Database initialized")

    yield  # App is running

    logger.info("Shutting down")


app = FastAPI(
    title="Self-Healing Web Intelligence Agent",
    description=(
        "Monitors lobste.rs using Bright Data Scraper Studio, "
        "detects changes, analyzes with LLM, and self-heals when scrapers break."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# CORS — allow the React frontend to talk to us
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(scraper.router)
app.include_router(data.router)
app.include_router(health.router)


@app.get("/")
async def root():
    """Root endpoint — redirect to docs for easy exploration."""
    return {
        "service": "Self-Healing Web Intelligence Agent",
        "docs": "/docs",
        "health": "/api/health",
        "target": settings.target_url,
    }
