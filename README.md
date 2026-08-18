# 🔄 Self-Healing Web Intelligence Agent

> A web intelligence system that scrapes, monitors, and self-heals — built with [Bright Data Scraper Studio](https://brightdata.com/products/scraper-studio).

**Built for the [Into the Scrape-Verse Hackathon](https://wemakedevs.org) by WeMakeDevs × Bright Data**

---

## 🎯 What It Does

This application monitors [Lobsters](https://lobste.rs) — a niche, invite-only tech link aggregation community — and:

1. **Scrapes** the front page using a custom Bright Data Scraper Studio collector
2. **Stores** structured data (story rankings, scores, tags, comments) with full history
3. **Detects changes** between snapshots (rank movements, score deltas, new/removed stories)
4. **Analyzes changes** using Google Gemini to explain *why* changes matter
5. **Self-heals** when the target website's structure changes, using `bdata scraper heal`

## 🏗️ Architecture

```
lobste.rs (public website)
    ↓
Bright Data Scraper Studio (custom c_* collector)
    ↓
Structured JSON
    ↓
FastAPI Backend → SQLite/PostgreSQL
    ↓
Change Detection Engine
    ↓
Google Gemini LLM Analysis
    ↓
React Dashboard + Notifications
```

### Self-Healing Flow

```
Website structure changes → Collector fails → Detect failure
    ↓
bdata scraper heal → AI repairs selectors → Same c_* Collector ID
    ↓
Re-run collector → Validate output → Resume pipeline ✅
```

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| Scraping | Bright Data Scraper Studio, custom Collector |
| Backend | Python 3.11, FastAPI, SQLAlchemy |
| Database | SQLite (dev) / PostgreSQL (prod) |
| LLM | Google Gemini (gemini-2.0-flash) |
| Frontend | React + Vite |
| CI/CD | GitHub Actions (scheduled scraping) |
| CLI | Bright Data CLI (`bdata`) for self-healing |

## 🚀 Quick Start

### Prerequisites

- Python 3.11+
- Node.js 18+
- Bright Data account with API token
- Google Gemini API key

### Setup

```bash
# Clone the repository
git clone https://github.com/YOUR_USERNAME/self-healing-web-intel.git
cd self-healing-web-intel

# Create environment file
cp .env.example .env
# Edit .env with your API keys

# Set up Python backend
cd backend
python -m venv .venv
.venv\Scripts\activate  # Windows
pip install -r requirements.txt

# Run database migrations
alembic upgrade head

# Start the backend
uvicorn app.main:app --reload

# In another terminal, start the frontend
cd frontend
npm install
npm run dev
```

### Install Bright Data CLI (for self-healing)

```bash
npm install -g @brightdata/cli
bdata login
```

## 📊 Example Output

See [`examples/sample_output.json`](examples/sample_output.json) for example structured data.

## 🎥 Demo Video

> _Coming soon_

## 📄 License

MIT
