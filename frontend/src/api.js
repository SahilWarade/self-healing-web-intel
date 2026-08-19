/**
 * API Client — all backend communication lives here.
 *
 * WHY isolated: If the API URL or shape changes, we fix it in ONE place.
 * Every function returns parsed JSON or throws a descriptive error.
 */

const API = 'http://localhost:8000/api';

/**
 * Generic fetch wrapper with error handling.
 * Handles both GET and POST, returns parsed JSON.
 */
async function request(path, options = {}) {
  const url = `${API}${path}`;
  const config = {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  };

  const res = await fetch(url, config);

  if (!res.ok) {
    const text = await res.text().catch(() => 'Unknown error');
    throw new Error(`${res.status}: ${text}`);
  }

  return res.json();
}

// --- Public API methods ---

export const api = {
  /** Health check — returns { status, service, target, collector_id } */
  health:          () => request('/health'),

  /** List all snapshots (most recent first) */
  snapshots:       () => request('/data/snapshots'),

  /** Get the latest completed snapshot with its stories */
  latestSnapshot:  () => request('/data/snapshots/latest'),

  /** Get changes between the two most recent snapshots + LLM analysis */
  latestChanges:   () => request('/data/changes/latest?include_llm=true'),

  /** List all self-healing events */
  healEvents:      () => request('/heal/events'),

  /** Trigger a full scrape pipeline (blocks until complete) */
  triggerScrape:   () => request('/scraper/collect', { method: 'POST' }),

  /** Manually trigger self-healing */
  triggerHeal: (reason) =>
    request('/heal/trigger', {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),
};
