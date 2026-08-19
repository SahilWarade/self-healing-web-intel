/**
 * Self-Healing Web Intelligence Agent — Dashboard
 *
 * Single-page dashboard showing:
 * 1. Health status & action buttons
 * 2. Stats overview (snapshots, stories, changes, heals)
 * 3. Stories table from latest snapshot
 * 4. Sidebar: changes list + LLM analysis
 * 5. Heal events timeline
 *
 * Auto-refreshes every 60 seconds. All data fetched in parallel.
 */

import { useState, useEffect, useCallback } from 'react';
import { api } from './api';

// --- Helper: friendly time ago ---
function timeAgo(dateStr) {
  if (!dateStr) return '';
  const diff = Date.now() - new Date(dateStr).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return `${Math.floor(hrs / 24)}d ago`;
}

// --- Helper: change type → icon + label ---
function changeDisplay(type) {
  const map = {
    new:            { icon: '🆕', label: 'New story', cls: 'new' },
    removed:        { icon: '🚫', label: 'Removed',   cls: 'removed' },
    rank_change:    { icon: '📊', label: 'Rank shift', cls: 'rank' },
    score_change:   { icon: '⬆️', label: 'Score Δ',   cls: 'score' },
    comment_change: { icon: '💬', label: 'Comments',  cls: 'comment' },
  };
  return map[type] || { icon: '🔄', label: type, cls: 'rank' };
}

// --- Helper: format change detail text ---
function changeDetailText(change) {
  const d = change.details || {};
  switch (change.change_type) {
    case 'new':
      return `Appeared at #${d.rank ?? '?'} with ${d.score ?? 0} votes`;
    case 'removed':
      return `Dropped off (was #${d.last_rank ?? '?'})`;
    case 'rank_change':
      return `#${d.old_rank} → #${d.new_rank} (${d.direction === 'up' ? '↑' : '↓'}${Math.abs(d.delta || 0)})`;
    case 'score_change':
      return `${d.old_score} → ${d.new_score} (${d.delta > 0 ? '+' : ''}${d.delta})`;
    case 'comment_change':
      return `${d.old_count} → ${d.new_count} (+${d.delta})`;
    default:
      return JSON.stringify(d);
  }
}


export default function App() {
  // --- State ---
  const [health, setHealth]           = useState(null);
  const [snapshots, setSnapshots]     = useState([]);
  const [latest, setLatest]           = useState(null);
  const [changes, setChanges]         = useState(null);
  const [healEvents, setHealEvents]   = useState([]);
  const [loading, setLoading]         = useState(true);
  const [scraping, setScraping]       = useState(false);
  const [healing, setHealing]         = useState(false);
  const [lastRefresh, setLastRefresh] = useState(null);

  // --- Fetch all dashboard data in parallel ---
  const refresh = useCallback(async () => {
    try {
      const [h, snaps, snap, ch, heals] = await Promise.allSettled([
        api.health(),
        api.snapshots(),
        api.latestSnapshot(),
        api.latestChanges(),
        api.healEvents(),
      ]);

      if (h.status === 'fulfilled')     setHealth(h.value);
      if (snaps.status === 'fulfilled')  setSnapshots(snaps.value);
      if (snap.status === 'fulfilled')   setLatest(snap.value);
      if (ch.status === 'fulfilled')     setChanges(ch.value);
      if (heals.status === 'fulfilled')  setHealEvents(heals.value);
      setLastRefresh(new Date().toLocaleTimeString());
    } catch (err) {
      console.error('Dashboard refresh failed:', err);
    } finally {
      setLoading(false);
    }
  }, []);

  // Auto-refresh every 60s
  useEffect(() => {
    refresh();
    const id = setInterval(refresh, 60_000);
    return () => clearInterval(id);
  }, [refresh]);

  // --- Actions ---
  const handleScrape = async () => {
    setScraping(true);
    try {
      await api.triggerScrape();
      await refresh();
    } catch (err) {
      alert(`Scrape failed: ${err.message}`);
    } finally {
      setScraping(false);
    }
  };

  const handleHeal = async () => {
    setHealing(true);
    try {
      await api.triggerHeal('Manual heal triggered from dashboard');
      await refresh();
    } catch (err) {
      alert(`Heal failed: ${err.message}`);
    } finally {
      setHealing(false);
    }
  };

  // --- Initial loading state ---
  if (loading) {
    return (
      <>
        <div className="bg-glow" />
        <div className="app-container">
          <div className="loading-spinner">
            <div className="spinner" />
            Loading Web Intelligence Agent...
          </div>
        </div>
      </>
    );
  }

  const isHealthy = health?.status === 'healthy';
  const stories = latest?.stories || [];
  const changeList = changes?.changes || [];
  const stats = changes?.summary_stats || {};

  return (
    <>
      <div className="bg-glow" />
      <div className="app-container">

        {/* ====== NAVBAR ====== */}
        <nav className="navbar">
          <div className="navbar-brand">
            <div className="navbar-logo">⚡</div>
            <div>
              <div className="navbar-title">Self-Healing Web Intel</div>
              <div className="navbar-subtitle">lobste.rs · Bright Data Scraper Studio</div>
            </div>
          </div>
          <div className="navbar-actions">
            <div className="navbar-status">
              <span className={`status-dot ${isHealthy ? 'healthy' : 'error'}`} />
              {isHealthy ? 'Connected' : 'Offline'}
              {lastRefresh && <span style={{ marginLeft: 8, opacity: 0.5 }}>· {lastRefresh}</span>}
            </div>
            <button className="btn btn-outline btn-sm" onClick={refresh}>🔄 Refresh</button>
            <button className="btn btn-danger btn-sm" onClick={handleHeal} disabled={healing}>
              {healing ? '⏳ Healing...' : '🩺 Heal'}
            </button>
            <button className="btn btn-primary" onClick={handleScrape} disabled={scraping}>
              {scraping ? '⏳ Scraping...' : '⚡ Scrape Now'}
            </button>
          </div>
        </nav>

        {/* ====== STATS ROW ====== */}
        <div className="stats-grid">
          <div className="stat-card">
            <div className="stat-label">Snapshots</div>
            <div className="stat-value blue">{snapshots.length}</div>
            <div className="stat-detail">
              {snapshots.length > 0
                ? `Latest: ${timeAgo(snapshots[0]?.collected_at)}`
                : 'No data yet'}
            </div>
          </div>
          <div className="stat-card">
            <div className="stat-label">Stories Tracked</div>
            <div className="stat-value green">{stories.length}</div>
            <div className="stat-detail">From latest snapshot</div>
          </div>
          <div className="stat-card">
            <div className="stat-label">Changes Detected</div>
            <div className="stat-value purple">{changeList.length}</div>
            <div className="stat-detail">
              {stats.new_stories ? `+${stats.new_stories} new` : ''}
              {stats.removed ? ` -${stats.removed} gone` : ''}
              {!stats.new_stories && !stats.removed ? 'Between last 2 runs' : ''}
            </div>
          </div>
          <div className="stat-card">
            <div className="stat-label">Heal Events</div>
            <div className="stat-value amber">{healEvents.length}</div>
            <div className="stat-detail">
              {healEvents.filter(e => e.success).length} successful
            </div>
          </div>
        </div>

        {/* ====== MAIN CONTENT: STORIES + SIDEBAR ====== */}
        <div className="content-grid">

          {/* --- Stories Table --- */}
          <div>
            <div className="card">
              <div className="card-header">
                <span className="section-title">📊 Front Page Stories</span>
                {latest && (
                  <span className="section-badge badge-blue">
                    {latest.story_count} stories · {timeAgo(latest.collected_at)}
                  </span>
                )}
              </div>
              <div className="card-body" style={{ padding: 0 }}>
                {stories.length > 0 ? (
                  <table className="stories-table">
                    <thead>
                      <tr>
                        <th style={{ width: 50 }}>#</th>
                        <th>Story</th>
                        <th style={{ width: 70 }}>Score</th>
                        <th style={{ width: 90 }}>Comments</th>
                        <th>Tags</th>
                      </tr>
                    </thead>
                    <tbody>
                      {stories.map((s, i) => (
                        <tr key={s.story_id || i}>
                          <td className="story-rank">{s.rank || i + 1}</td>
                          <td>
                            <div className="story-title">
                              <a href={s.url} target="_blank" rel="noreferrer">{s.title}</a>
                            </div>
                            <div className="story-domain">
                              {s.domain && `${s.domain} · `}{s.author && `by ${s.author}`}
                            </div>
                          </td>
                          <td className="story-score">▲ {s.score}</td>
                          <td className="story-comments">💬 {s.comment_count}</td>
                          <td>
                            <div className="story-tags">
                              {(s.tags || []).map(t => (
                                <span key={t} className="tag">{t}</span>
                              ))}
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <div className="empty-state">
                    <div className="empty-state-icon">📡</div>
                    <div className="empty-state-text">No stories collected yet</div>
                    <div className="empty-state-hint">
                      Click "⚡ Scrape Now" to collect your first snapshot
                    </div>
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* --- Sidebar: Changes + LLM --- */}
          <div className="sidebar">
            {/* LLM Analysis Card */}
            {changes?.llm_analysis && (
              <div className="card llm-card">
                <div className="card-body">
                  <div className="llm-label">✨ Gemini Analysis</div>
                  <div className="llm-analysis">{changes.llm_analysis}</div>
                </div>
              </div>
            )}

            {/* Changes List */}
            <div className="card">
              <div className="card-header">
                <span className="section-title">🔄 Recent Changes</span>
                {changeList.length > 0 && (
                  <span className="section-badge badge-purple">{changeList.length}</span>
                )}
              </div>
              <div className="card-body">
                {changeList.length > 0 ? (
                  <div className="changes-list">
                    {changeList.slice(0, 15).map((c, i) => {
                      const disp = changeDisplay(c.change_type);
                      return (
                        <div key={i} className="change-item">
                          <div className={`change-icon ${disp.cls}`}>{disp.icon}</div>
                          <div className="change-content">
                            <div className="change-title">{c.title}</div>
                            <div className="change-detail">{changeDetailText(c)}</div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <div className="empty-state">
                    <div className="empty-state-icon">🔍</div>
                    <div className="empty-state-text">No changes yet</div>
                    <div className="empty-state-hint">Need 2+ snapshots to detect changes</div>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>

        {/* ====== HEAL TIMELINE ====== */}
        <div className="card" style={{ marginBottom: 32 }}>
          <div className="card-header">
            <span className="section-title">🩺 Self-Healing Timeline</span>
            {healEvents.length > 0 && (
              <span className={`section-badge ${healEvents[0]?.success ? 'badge-green' : 'badge-red'}`}>
                {healEvents.filter(e => e.success).length}/{healEvents.length} successful
              </span>
            )}
          </div>
          <div className="card-body">
            {healEvents.length > 0 ? (
              <div className="heal-timeline">
                {healEvents.map(ev => (
                  <div key={ev.id} className="heal-event">
                    <div className={`heal-status ${ev.success ? 'success' : ev.status === 'healing' ? 'healing' : 'failed'}`} />
                    <div className="heal-info">
                      <div className="heal-reason">{ev.trigger_reason || 'Self-healing triggered'}</div>
                      <div className="heal-time">
                        {new Date(ev.triggered_at).toLocaleString()}
                        {ev.completed_at && ` · completed ${timeAgo(ev.completed_at)}`}
                      </div>
                    </div>
                    <span className={`section-badge ${ev.success ? 'badge-green' : 'badge-red'}`}>
                      {ev.success ? '✅ Healed' : ev.status === 'healing' ? '⏳ In progress' : '❌ Failed'}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <div className="empty-state">
                <div className="empty-state-icon">🛡️</div>
                <div className="empty-state-text">No healing events</div>
                <div className="empty-state-hint">The scraper hasn't needed repair yet — system is stable</div>
              </div>
            )}
          </div>
        </div>

        {/* ====== FOOTER ====== */}
        <footer style={{ textAlign: 'center', padding: '24px 0 48px', color: 'var(--text-muted)', fontSize: '0.75rem' }}>
          Self-Healing Web Intelligence Agent · Built for Into the Scrape-Verse Hackathon ·
          Powered by <a href="https://brightdata.com" target="_blank" rel="noreferrer" style={{ color: 'var(--accent-blue)' }}>Bright Data</a> Scraper Studio
        </footer>
      </div>
    </>
  );
}
