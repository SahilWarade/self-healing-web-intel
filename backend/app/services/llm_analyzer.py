"""
LLM analysis service — uses Google Gemini to explain detected changes.

WHY Gemini: Free tier, fast, good at structured reasoning. We send it
the change report and ask it to explain what's happening in plain English.

Uses `google-genai` SDK with 'gemini-flash-latest' model alias.
"""

import logging
from google import genai
from app.config import get_settings
from app.schemas import ChangeReport

logger = logging.getLogger(__name__)
settings = get_settings()

SYSTEM_PROMPT = """You are an analyst monitoring Lobsters (lobste.rs), a niche,
invite-only technology link aggregation community similar to Hacker News but
smaller and more focused. You analyze changes in story rankings, scores, and
activity to identify interesting trends.

When given a change report, provide:
1. A brief 1-2 sentence summary of the overall trend
2. The most notable changes and why they matter
3. Any patterns you notice (e.g., topic clustering, velocity of engagement)

Keep your analysis concise (under 200 words), insightful, and conversational.
Focus on what a tech professional would find interesting.
Do NOT just restate the numbers — interpret them."""


async def analyze_changes(report: ChangeReport) -> str:
    """
    Send a change report to Gemini and get a natural language analysis.
    Returns the LLM's analysis as a string.
    """
    if not settings.gemini_api_key or settings.gemini_api_key == "your_gemini_api_key_here":
        logger.warning("Gemini API key not configured — LLM analysis disabled")
        return "LLM analysis unavailable — Gemini API key not configured."

    change_lines = []
    for c in report.changes:
        if c.change_type == "new":
            change_lines.append(
                f"  NEW: \"{c.title}\" appeared at rank #{c.details.get('rank', '?')} "
                f"with {c.details.get('score', 0)} votes, tags: {c.details.get('tags', [])}"
            )
        elif c.change_type == "removed":
            change_lines.append(
                f"  GONE: \"{c.title}\" dropped off (was rank #{c.details.get('last_rank', '?')})"
            )
        elif c.change_type == "rank_change":
            direction = c.details.get("direction", "?")
            symbol = "↑" if direction == "up" else "↓"
            change_lines.append(
                f"  {symbol} \"{c.title}\" moved {direction} "
                f"#{c.details.get('old_rank')} → #{c.details.get('new_rank')}"
            )
        elif c.change_type == "score_change":
            delta = c.details.get("delta", 0)
            sign = "+" if delta > 0 else ""
            change_lines.append(
                f"  VOTES: \"{c.title}\" score {sign}{delta} "
                f"({c.details.get('old_score')} → {c.details.get('new_score')})"
            )
        elif c.change_type == "comment_change":
            delta = c.details.get("delta", 0)
            change_lines.append(
                f"  COMMENTS: \"{c.title}\" +{delta} comments "
                f"({c.details.get('old_count')} → {c.details.get('new_count')})"
            )

    change_text = "\n".join(change_lines) if change_lines else "No changes detected."

    user_prompt = f"""Here's a change report between two snapshots of the Lobsters front page:

Summary: {report.summary_stats.get('new_stories', 0)} new stories, \
{report.summary_stats.get('removed', 0)} removed, \
{report.summary_stats.get('rank_changes', 0)} rank changes, \
{report.summary_stats.get('score_changes', 0)} score changes, \
{report.summary_stats.get('comment_changes', 0)} comment changes.

Detailed changes:
{change_text}

Analyze these changes. What's interesting? What trends do you see?"""

    candidate_models = ["gemini-flash-latest", "gemini-flash-lite-latest", "gemini-2.5-flash"]
    last_error = None

    client = genai.Client(api_key=settings.gemini_api_key)

    for model_name in candidate_models:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=SYSTEM_PROMPT + "\n\n" + user_prompt,
            )
            analysis = response.text.strip()
            logger.info(f"Gemini analysis generated using {model_name} ({len(analysis)} chars)")
            return analysis
        except Exception as e:
            last_error = e
            logger.warning(f"Model {model_name} failed: {e}")

    logger.error(f"Gemini analysis failed on all candidate models: {last_error}")
    return f"LLM analysis failed: {str(last_error)}"
