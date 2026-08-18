"""
Bright Data service — isolated integration with the Bright Data API.

WHY isolated: This module is the ONLY place that talks to Bright Data.
If their API changes, we fix it here and nothing else breaks.

FLOW:
1. trigger_collection() → POST to Bright Data API → get snapshot_id
2. check_status() → GET status of a running collection
3. get_results() → GET the collected JSON data when ready
4. poll_until_ready() → Convenience: trigger + wait + return results
"""

import logging
import asyncio
import httpx
from typing import Optional
from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

# Bright Data API base URL
BD_API_BASE = "https://api.brightdata.com"


class BrightDataError(Exception):
    """Raised when Bright Data API returns an error."""
    pass


class BrightDataService:
    """Client for the Bright Data Data Collector API."""

    def __init__(self):
        self.api_token = settings.bright_data_api_token
        self.collector_id = settings.bright_data_collector_id
        self.headers = {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json",
        }

    async def trigger_collection(self, urls: Optional[list[str]] = None) -> str:
        """
        Trigger a collection run on our custom collector.

        Returns the snapshot_id (s_xxxxx) that we use to poll status and
        retrieve results.

        If no URLs are provided, the collector uses its default configured URL.
        """
        endpoint = f"{BD_API_BASE}/dca/trigger"
        params = {"collector": self.collector_id, "queue_next": 1}

        # Build request body — list of URL objects, or empty for default
        body = [{"url": u} for u in urls] if urls else [{"url": settings.target_url}]

        logger.info(f"Triggering collection on collector {self.collector_id}")

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                endpoint, params=params, headers=self.headers, json=body
            )

            if response.status_code != 200:
                error_text = response.text
                logger.error(f"Bright Data trigger failed: {response.status_code} - {error_text}")
                raise BrightDataError(f"Trigger failed ({response.status_code}): {error_text}")

            data = response.json()
            snapshot_id = data.get("snapshot_id") or data.get("collection_id")

            if not snapshot_id:
                raise BrightDataError(f"No snapshot_id in response: {data}")

            logger.info(f"Collection triggered. Snapshot ID: {snapshot_id}")
            return snapshot_id

    async def check_status(self, snapshot_id: str) -> str:
        """
        Check the status of a collection run.
        Returns: "running", "ready", or "failed"
        """
        endpoint = f"{BD_API_BASE}/dca/dataset"
        params = {"id": snapshot_id}

        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(
                endpoint, params=params, headers=self.headers
            )

            if response.status_code == 200:
                # If we get actual data back, it's ready
                content_type = response.headers.get("content-type", "")
                if "application/json" in content_type:
                    data = response.json()
                    if isinstance(data, list):
                        return "ready"
                    return data.get("status", "running")
                return "ready"
            elif response.status_code == 202:
                return "running"
            else:
                logger.error(f"Status check failed: {response.status_code}")
                return "failed"

    async def get_results(self, snapshot_id: str) -> list[dict]:
        """
        Retrieve the collected data for a completed snapshot.
        Returns a list of structured data records.
        """
        endpoint = f"{BD_API_BASE}/dca/dataset"
        params = {"id": snapshot_id, "format": "json"}

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                endpoint, params=params, headers=self.headers
            )

            if response.status_code != 200:
                raise BrightDataError(
                    f"Failed to get results ({response.status_code}): {response.text}"
                )

            data = response.json()
            if not isinstance(data, list):
                raise BrightDataError(f"Unexpected response format: {type(data)}")

            logger.info(f"Retrieved {len(data)} records from snapshot {snapshot_id}")
            return data

    async def poll_until_ready(
        self, snapshot_id: str, max_wait: int = 300, interval: int = 10
    ) -> list[dict]:
        """
        Poll a snapshot until it's ready, then return the results.

        Args:
            snapshot_id: The snapshot to poll
            max_wait: Maximum seconds to wait before timing out
            interval: Seconds between status checks

        Returns: List of collected data records
        """
        elapsed = 0
        while elapsed < max_wait:
            status = await self.check_status(snapshot_id)
            logger.info(f"Snapshot {snapshot_id} status: {status} ({elapsed}s elapsed)")

            if status == "ready":
                return await self.get_results(snapshot_id)
            elif status == "failed":
                raise BrightDataError(f"Collection failed for snapshot {snapshot_id}")

            await asyncio.sleep(interval)
            elapsed += interval

        raise BrightDataError(f"Timeout: snapshot {snapshot_id} not ready after {max_wait}s")

    def validate_results(self, results: list[dict]) -> tuple[bool, str]:
        """
        Validate that scraped results have the expected structure.
        Returns (is_valid, error_message).

        This is critical for self-healing: if validation fails, we know
        the scraper is broken and needs healing.
        """
        if not results:
            return False, "Empty results — collector returned no data"

        required_fields = ["title", "story_id"]
        sample = results[0]

        missing = [f for f in required_fields if f not in sample or not sample[f]]
        if missing:
            return False, f"Missing required fields: {missing}"

        # Check that we got a reasonable number of stories
        if len(results) < 3:
            return False, f"Too few results ({len(results)}) — expected at least 3 stories"

        return True, ""
